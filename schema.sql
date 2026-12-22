CREATE TABLE IF NOT EXISTS foods (
  id SERIAL PRIMARY KEY,
  name VARCHAR(80) NOT NULL,
  category VARCHAR(40) NOT NULL,
  price NUMERIC(8,2) NOT NULL CHECK (price > 0),
  emoji VARCHAR(8) NOT NULL DEFAULT '🍽️',
  available BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS orders (
  id SERIAL PRIMARY KEY,
  order_no VARCHAR(20) UNIQUE NOT NULL,
  customer VARCHAR(60) NOT NULL,
  table_no VARCHAR(10) NOT NULL,
  total NUMERIC(10,2) NOT NULL,
  status VARCHAR(10) NOT NULL DEFAULT 'Pending'
    CHECK (status IN ('Pending','Preparing','Ready','Completed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS order_items (
  id SERIAL PRIMARY KEY,
  order_id INT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  food_id INT REFERENCES foods(id) ON DELETE SET NULL,
  name VARCHAR(80) NOT NULL,
  price NUMERIC(8,2) NOT NULL,
  qty INT NOT NULL CHECK (qty > 0)
);
INSERT INTO foods (name, category, price, emoji)
SELECT * FROM (VALUES
  ('Gobi 65','Starters',120,'🥦'), ('Chicken 65','Starters',180,'🍗'),
  ('Masala Dosa','Tiffin',90,'🥞'), ('Idli (3 pcs)','Tiffin',50,'⚪'),
  ('Veg Meals','Main Course',140,'🍛'), ('Chicken Biryani','Main Course',220,'🍚'),
  ('Paneer Butter Masala','Main Course',180,'🧀'), ('Parotta (2 pcs)','Main Course',60,'🫓'),
  ('Filter Coffee','Drinks',30,'☕'), ('Fresh Lime Soda','Drinks',50,'🍋'),
  ('Gulab Jamun','Desserts',60,'🍮'), ('Ice Cream','Desserts',70,'🍨')
) AS sample
WHERE NOT EXISTS (SELECT 1 FROM foods);