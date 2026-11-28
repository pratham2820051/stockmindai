export interface User {
  id: number;
  email: string;
  full_name: string;
  phone: string;
  role: "customer" | "seller" | "admin";
  created_at: string;
}

export interface Category {
  id: number;
  name: string;
  slug: string;
  description: string;
  image_url: string;
}

export interface ProductImage {
  id: number;
  url: string;
  alt_text: string;
  sort_order: number;
}

export interface ProductVariant {
  id: number;
  sku: string;
  size: string;
  color: string;
  price_delta: number;
  stock_quantity: number;
}

export interface Product {
  id: number;
  category_id: number;
  category_name: string;
  category_slug: string;
  name: string;
  slug: string;
  sku: string;
  description: string;
  specifications: string;
  price: number;
  compare_at_price?: number | null;
  stock_quantity: number;
  reorder_point: number;
  lead_time_days: number;
  safety_stock: number;
  inbound_stock: number;
  is_active: boolean;
  is_featured: boolean;
  is_demo_data: boolean;
  images: ProductImage[];
  variants: ProductVariant[];
}

export interface CartItem {
  id: number;
  product_id: number;
  variant_id?: number | null;
  product_name: string;
  product_slug: string;
  sku: string;
  size: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  available_stock: number;
  image_url: string;
}

export interface Cart {
  id: number;
  items: CartItem[];
  item_count: number;
  subtotal: number;
}

export interface OrderItem {
  id: number;
  product_id: number;
  product_name: string;
  sku: string;
  size: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  image_url?: string;
}

export interface Order {
  id: number;
  order_number: string;
  customer_name: string;
  customer_email: string;
  customer_phone: string;
  shipping_address: string;
  status: string;
  payment_status: string;
  subtotal: number;
  shipping_fee: number;
  total_amount: number;
  is_demo_data: boolean;
  created_at: string;
  items: OrderItem[];
}
