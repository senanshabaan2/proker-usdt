create extension if not exists pgcrypto;

create table if not exists profiles (
  telegram_id bigint primary key,
  username text,
  display_name text,
  phone text,
  account_verification_status text not null default 'unverified',
  sham_cash_verification_status text not null default 'unverified',
  created_at timestamptz not null default now()
);

create table if not exists app_settings (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists fee_tiers (
  id uuid primary key default gen_random_uuid(),
  min_amount numeric(24,8) not null,
  max_amount numeric(24,8),
  fee numeric(24,8) not null,
  enabled boolean not null default true,
  created_at timestamptz not null default now(),
  check (min_amount >= 0 and fee >= 0),
  check (max_amount is null or max_amount >= min_amount)
);

create table if not exists orders (
  id uuid primary key default gen_random_uuid(),
  creator_telegram_id bigint not null references profiles(telegram_id),
  side text not null check (side in ('buy','sell')),
  usdt_amount numeric(24,8) not null check (usdt_amount > 0),
  fiat_currency text not null,
  fiat_amount numeric(24,8) not null check (fiat_amount > 0),
  payment_method text not null,
  status text not null default 'open',
  created_at timestamptz not null default now()
);

create table if not exists escrow_trades (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references orders(id),
  buyer_telegram_id bigint not null references profiles(telegram_id),
  seller_telegram_id bigint not null references profiles(telegram_id),
  deposit_address text,
  required_usdt numeric(24,8) not null,
  received_usdt numeric(24,8) not null default 0,
  deposit_deadline timestamptz,
  deposit_status text not null default 'waiting',
  fiat_payment_status text not null default 'not_started',
  buyer_receipt_confirmed boolean not null default false,
  final_release_confirmed boolean not null default false,
  dispute_status text not null default 'none',
  status text not null default 'awaiting_deposit',
  created_at timestamptz not null default now()
);

create table if not exists blockchain_transactions (
  tx_hash text primary key,
  trade_id uuid not null references escrow_trades(id),
  token_contract text not null,
  from_address text not null,
  to_address text not null,
  amount numeric(24,8) not null,
  block_number bigint not null,
  confirmations integer not null,
  verified boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists audit_log (
  id uuid primary key default gen_random_uuid(),
  actor_telegram_id bigint,
  action text not null,
  entity_type text not null,
  entity_id text,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

\n-- Render ADMIN_IDS defines the owner. The owner can manage these additional admins.
create table if not exists admins (
  telegram_id bigint primary key,
  added_by bigint not null,
  created_at timestamptz not null default now()
);

-- One unique deposit address per trade. Derivation index is unique and never reused.
create table if not exists deposit_address_pool (
  id uuid primary key default gen_random_uuid(),
  trade_id uuid not null unique references escrow_trades(id),
  derivation_index bigint not null unique,
  deposit_address text not null unique,
  network text not null default 'BEP20',
  status text not null default 'assigned',
  created_at timestamptz not null default now()
);

-- Indexes used by the admin operations screen.
create index if not exists idx_escrow_trades_status_created
  on escrow_trades(status, created_at desc);
create index if not exists idx_blockchain_transactions_trade
  on blockchain_transactions(trade_id, created_at desc);

-- Auditable requests for future sweeps. No private keys are stored here.
create table if not exists sweep_requests (
  id uuid primary key default gen_random_uuid(),
  source_address text not null,
  destination_address text not null,
  token_contract text not null,
  amount numeric(24,8) not null check (amount > 0),
  status text not null default 'awaiting_signer',
  requested_by bigint not null,
  tx_hash text unique,
  error_message text,
  created_at timestamptz not null default now(),
  completed_at timestamptz
);

-- Fields for configurable public buy/sell offers (safe migration for existing installs).
alter table orders add column if not exists price_per_usdt numeric(24,8);
alter table orders add column if not exists min_usdt numeric(24,8);
alter table orders add column if not exists max_usdt numeric(24,8);
alter table orders add column if not exists negotiable boolean not null default false;
alter table orders add column if not exists note text not null default '';
alter table orders add column if not exists channel_id text;
alter table orders add column if not exists channel_message_id bigint;
create index if not exists idx_orders_status_created on orders(status, created_at desc);

-- Optional defaults; administrators can replace these through bot commands.
insert into app_settings(key, value) values
 ('payment_methods', '{"items":["شام كاش – ليرة سورية","شام كاش – دولار","سيرياتل كاش"]}'::jsonb),
 ('order_notes', '{"items":["بدون ملاحظات"]}'::jsonb)
on conflict (key) do nothing;

-- Remove the legacy fixed payment-method constraint so admins can define labels/options.
alter table orders drop constraint if exists orders_payment_method_check;
