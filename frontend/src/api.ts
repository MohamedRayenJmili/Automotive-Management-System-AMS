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
  description: string | null;
  brand_id: string | null;
  brand_name: string | null;
  unit_id: string;
  unit_code: string | null;
  minimum_stock: string | null;
  sale_price: string | null;
  sale_price_ttc: string | null;
  sale_tax_rate: string | null;
  purchase_price: string | null;
  stock_quantity: string;
  vehicle_summaries: string[];
  is_active: boolean;
};

export type Vehicle = {
  id: string;
  make: string;
  model: string;
  generation: string | null;
  model_code: string | null;
  body_code: string | null;
  trim: string | null;
  engine_code: string | null;
  engine_description: string | null;
  engine_displacement_cc: string | null;
  fuel_type: string | null;
  power_kw: string | null;
  production_start_year: number | null;
  production_end_year: number | null;
  notes: string | null;
  is_active: boolean;
  summary: string;
};

export type ProductFitment = {
  id: string;
  product_id: string;
  vehicle: Vehicle;
  start_year: number | null;
  end_year: number | null;
  source_name: string | null;
  source_application: string | null;
  notes: string | null;
  is_active: boolean;
};

export type Brand = {
  id: string;
  name: string;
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

export type Party = {
  id: string;
  party_type: "customer" | "supplier" | "both";
  display_name: string;
  legal_name: string | null;
  tax_identifier: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  is_active: boolean;
};

export type DocumentLine = {
  id: string;
  line_number: number;
  product_id: string;
  product_reference: string;
  product_designation: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  source_location_id: string | null;
  destination_location_id: string | null;
  net_amount: string;
  discount_amount: string;
  taxable_amount: string;
  tax_amount: string;
  total_amount: string;
};

export type BusinessDocument = {
  id: string;
  shop_id: string;
  document_type: "sale" | "purchase" | "quote";
  status: "draft" | "validated" | "cancelled";
  document_number: string | null;
  third_party_id: string | null;
  currency: string;
  tax_regime: string | null;
  tax_mode: "assujetti" | "non_assujetti";
  settlement_method: string | null;
  reference_number: string | null;
  document_date: string;
  subtotal: string;
  discount_percent: string;
  discount_amount: string;
  tax_amount: string;
  stamp_amount: string;
  total_amount: string;
  paid_amount: string;
  outstanding_amount: string;
  payment_status: "unpaid" | "partially_paid" | "paid";
  lines: DocumentLine[];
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

export async function downloadPdf(
  path: string,
  token: string,
  filename: string,
): Promise<void> {
  const response = await fetch(`/api${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
