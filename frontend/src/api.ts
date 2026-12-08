export type User = {
  id: string;
  username: string;
  full_name: string;
  organization_id: string;
  is_admin: boolean;
};

export type Product = {
  id: string;
  internal_reference: string;
  designation: string;
  brand_name: string | null;
  unit_id: string;
  unit_code: string | null;
  minimum_stock: string | null;
  stock_quantity: string;
  is_active: boolean;
};

export type Location = {
  id: string;
  shop_id: string;
  location_code: string;
  name: string;
  location_type: string;
  is_active: boolean;
};

export type Balance = {
  product_id: string;
  product_reference: string;
  product_designation: string;
  location_id: string;
  location_code: string;
  location_name: string;
  quantity: string;
  minimum_stock: string | null;
};

export type Movement = {
  transaction_id: string;
  transaction_type: string;
  product_id: string;
  product_reference: string;
  product_designation: string;
  quantity: string;
  source_location_code: string | null;
  destination_location_code: string | null;
  reference_number: string | null;
  reason: string | null;
  transaction_date: string;
};

export type Unit = {
  id: string;
  code: string;
  name: string;
  decimal_places: number;
};

export type Login = {
  access_token: string;
  user: User;
  shops: string[];
};

export async function api<T>(
  path: string,
  token: string | null,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`/api${path}`, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}
