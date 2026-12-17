"""Read-only BEP20 inspection. Signing is deliberately handled by a separate signer."""
from web3 import Web3
from config import settings

ERC20_ABI = [
    {"constant": True, "inputs": [{"name": "owner", "type": "address"}], "name": "balanceOf", "outputs": [{"name": "balance", "type": "uint256"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "symbol", "outputs": [{"name": "", "type": "string"}], "type": "function"},
]
BSC_CHAIN_ID = 56

def inspect_bep20_address(address: str) -> dict:
    if not settings.bsc_rpc_url or not settings.usdt_bep20_contract:
        raise RuntimeError("يجب ضبط BSC_RPC_URL وUSDT_BEP20_CONTRACT في Render أولاً")
    w3 = Web3(Web3.HTTPProvider(settings.bsc_rpc_url, request_kwargs={"timeout": 15}))
    if not w3.is_connected():
        raise RuntimeError("تعذر الاتصال بشبكة BNB Smart Chain")
    if w3.eth.chain_id != BSC_CHAIN_ID:
        raise RuntimeError(f"الشبكة غير صحيحة: chain_id={w3.eth.chain_id}، المطلوب 56")
    if not Web3.is_address(address):
        raise ValueError("عنوان BEP20 غير صالح")
    checksum = Web3.to_checksum_address(address)
    contract_address = Web3.to_checksum_address(settings.usdt_bep20_contract)
    code = w3.eth.get_code(contract_address)
    if not code:
        raise RuntimeError("عنوان عقد USDT المحدد لا يحتوي عقداً على الشبكة")
    token = w3.eth.contract(address=contract_address, abi=ERC20_ABI)
    decimals = token.functions.decimals().call()
    symbol = token.functions.symbol().call()
    if symbol.upper() != "USDT" or decimals != 18:
        raise RuntimeError(f"العقد لا يطابق خصائص USDT المتوقعة (symbol={symbol}, decimals={decimals})")
    raw = token.functions.balanceOf(checksum).call()
    bnb = w3.from_wei(w3.eth.get_balance(checksum), "ether")
    return {"address": checksum, "usdt": raw / (10 ** decimals), "bnb": float(bnb), "block": w3.eth.block_number, "contract": contract_address}
