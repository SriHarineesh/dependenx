-- Owned by User Service. Other services read this table directly (see their dependenx.yaml).
CREATE TABLE customers (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone_number TEXT,
    shipping_address TEXT
);
