
USE novamart_etl_db;

CREATE TABLE IF NOT EXISTS sales (
    order_id VARCHAR(20) PRIMARY KEY,
    order_date DATE,
    customer_id VARCHAR(20),
    product_id VARCHAR(20),
    quantity INT,
    unit_price DECIMAL(12,2),
    discount DECIMAL(12,2),
    store_id VARCHAR(20),
    gross_amount DECIMAL(14,2),
    net_sales DECIMAL(14,2),
    customer_name VARCHAR(100),
    customer_city VARCHAR(100),
    customer_matched BOOLEAN,
    product_name VARCHAR(150),
    category VARCHAR(100),
    product_matched BOOLEAN,
    store_name VARCHAR(150),
    region VARCHAR(50),
    store_matched BOOLEAN
) ENGINE=InnoDB;
