-- schema.sql  A small star schema for cost centre spend against budget.
--
-- One fact table at transaction grain, one at budget grain, four dimensions.
-- The two facts deliberately do not share a grain: spend is a document on a
-- date, a budget is a number agreed for a month. Forcing a budget onto a daily
-- calendar would invent precision nobody agreed to, so the budget carries
-- month_index and every comparison aggregates spend up to the month before it
-- joins. That is the one modelling decision in here worth defending out loud.
--
-- All data is invented for practice. Nothing comes from a real company.

DROP TABLE IF EXISTS fact_spend;
DROP TABLE IF EXISTS fact_budget;
DROP TABLE IF EXISTS dim_calendar;
DROP TABLE IF EXISTS dim_vendor;
DROP TABLE IF EXISTS dim_account;
DROP TABLE IF EXISTS dim_cost_centre;

CREATE TABLE dim_cost_centre (
    cost_centre_key   INTEGER PRIMARY KEY,
    cost_centre       TEXT    NOT NULL UNIQUE,   -- CC100 and so on
    cost_centre_name  TEXT    NOT NULL,
    function          TEXT    NOT NULL,          -- Commercial, Operations, Corporate
    owner             TEXT    NOT NULL,          -- who answers for the variance
    region            TEXT    NOT NULL
);

CREATE TABLE dim_account (
    account_key   INTEGER PRIMARY KEY,
    account       TEXT    NOT NULL UNIQUE,       -- GL account code
    account_name  TEXT    NOT NULL,
    account_group TEXT    NOT NULL,              -- Personnel, Logistics, Marketing, Overheads
    cost_type     TEXT    NOT NULL,              -- Fixed or Variable
    uom           TEXT    NOT NULL               -- what one unit of quantity means
);

CREATE TABLE dim_vendor (
    vendor_key         INTEGER PRIMARY KEY,
    vendor_code        TEXT    NOT NULL UNIQUE,
    vendor_name        TEXT    NOT NULL,
    spend_category     TEXT    NOT NULL,
    payment_terms_days INTEGER NOT NULL,
    city               TEXT    NOT NULL
);

CREATE TABLE dim_calendar (
    date_key      TEXT    PRIMARY KEY,           -- ISO date, the grain of fact_spend
    month         TEXT    NOT NULL,              -- 2026-07
    month_index   INTEGER NOT NULL,              -- 1 to 12, the grain of fact_budget
    month_name    TEXT    NOT NULL,
    quarter       INTEGER NOT NULL,
    fiscal_year   INTEGER NOT NULL,
    days_in_month INTEGER NOT NULL,
    is_month_end  INTEGER NOT NULL,
    is_weekend    INTEGER NOT NULL
);

-- Transaction grain. quantity and unit_cost are what make a unit cost outlier
-- findable at all: an amount on its own can only ever look large, never wrong.
CREATE TABLE fact_spend (
    txn_id          TEXT    PRIMARY KEY,
    date_key        TEXT    NOT NULL REFERENCES dim_calendar(date_key),
    cost_centre_key INTEGER NOT NULL REFERENCES dim_cost_centre(cost_centre_key),
    account_key     INTEGER NOT NULL REFERENCES dim_account(account_key),
    vendor_key      INTEGER NOT NULL REFERENCES dim_vendor(vendor_key),
    doc_no          TEXT    NOT NULL,
    quantity        REAL    NOT NULL,
    unit_cost       REAL    NOT NULL,
    amount          REAL    NOT NULL
);

-- Month grain, no date_key. See the note at the top of this file.
CREATE TABLE fact_budget (
    cost_centre_key INTEGER NOT NULL REFERENCES dim_cost_centre(cost_centre_key),
    account_key     INTEGER NOT NULL REFERENCES dim_account(account_key),
    month_index     INTEGER NOT NULL,
    budget_amount   REAL    NOT NULL,
    PRIMARY KEY (cost_centre_key, account_key, month_index)
);

CREATE INDEX idx_spend_date    ON fact_spend (date_key);
CREATE INDEX idx_spend_cc      ON fact_spend (cost_centre_key, account_key);
CREATE INDEX idx_spend_vendor  ON fact_spend (vendor_key);
