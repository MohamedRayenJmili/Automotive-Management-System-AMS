import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import {
  api,
  Balance,
  BusinessDocument,
  downloadPdf,
  Location,
  Party,
  Product,
} from "./api";

type DocumentKind = "sale" | "quote";
type TaxMode = "assujetti" | "non_assujetti";
type SettlementMethod = "unpaid" | "cash" | "card" | "bank_transfer" | "cheque" | "other";

type CartLine = {
  productId: string;
  quantity: string;
  unitPrice: string;
  taxRate: string;
  locationId: string;
  usesCatalogPrice: boolean;
};
type ProfitSafety = {
  maxDiscountPercent: number;
  missingCosts: string[];
  belowMinimum: string[];
  safe: boolean;
  verified: boolean;
};

type CustomerDraft = {
  display_name: string;
  legal_name: string;
  tax_identifier: string;
  phone: string;
  email: string;
  address: string;
};

const EMPTY_CUSTOMER: CustomerDraft = {
  display_name: "",
  legal_name: "",
  tax_identifier: "",
  phone: "",
  email: "",
  address: "",
};

const moneyFormat = new Intl.NumberFormat("fr-TN", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});
const quantityFormat = new Intl.NumberFormat("fr-TN", { maximumFractionDigits: 3 });

function roundMoney(value: number) {
  return Math.round((value + Number.EPSILON) * 1000) / 1000;
}

function money(value: number) {
  return `${moneyFormat.format(value)} TND`;
}

function catalogPrice(product: Product, taxMode: TaxMode) {
  return taxMode === "non_assujetti"
    ? product.sale_price_ttc ?? product.sale_price ?? ""
    : product.sale_price ?? "";
}

function profitSafety(
  lines: CartLine[],
  products: Product[],
  discountPercent: number,
  taxableAmounts: number[],
): ProfitSafety {
  let maximum = 100;
  const missingCosts: string[] = [];
  const belowMinimum: string[] = [];
  lines.forEach((line, index) => {
    const product = products.find((item) => item.id === line.productId);
    if (!product || product.purchase_price === null) {
      missingCosts.push(product?.internal_reference ?? line.productId);
      maximum = 0;
      return;
    }
    const quantity = Number(line.quantity || 0);
    const lineSubtotal = roundMoney(quantity * Number(line.unitPrice || 0));
    const minimumRevenue = roundMoney(
      quantity * Number(product.purchase_price) * 1.1,
    );
    const lineMaximum =
      lineSubtotal > 0
        ? ((lineSubtotal - minimumRevenue) / lineSubtotal) * 100
        : minimumRevenue === 0
          ? 100
          : 0;
    maximum = Math.min(maximum, lineMaximum);
    if ((taxableAmounts[index] ?? 0) + 0.0000001 < minimumRevenue) {
      belowMinimum.push(product.internal_reference);
    }
  });
  const maxDiscountPercent = Math.max(
    0,
    Math.min(100, Math.floor((maximum + 0.0000001) * 100) / 100),
  );
  return {
    maxDiscountPercent,
    missingCosts,
    belowMinimum,
    safe:
      belowMinimum.length === 0 &&
      discountPercent <= maxDiscountPercent &&
      (missingCosts.length === 0 || discountPercent === 0),
    verified: missingCosts.length === 0 && belowMinimum.length === 0,
  };
}

function documentTotals(
  lines: CartLine[],
  taxMode: TaxMode,
  discountText: string,
  stamp: string,
) {
  const subtotal = roundMoney(
    lines.reduce(
      (sum, line) =>
        sum + roundMoney(Number(line.quantity || 0) * Number(line.unitPrice || 0)),
      0,
    ),
  );
  const discountPercent = Number(discountText || 0);
  const discountAmount = roundMoney((subtotal * discountPercent) / 100);
  let remainingDiscount = discountAmount;
  let taxAmount = 0;
  let lineTotal = 0;
  const taxableAmounts: number[] = [];

  lines.forEach((line, index) => {
    const net = roundMoney(Number(line.quantity || 0) * Number(line.unitPrice || 0));
    const allocatedDiscount =
      index === lines.length - 1
        ? remainingDiscount
        : subtotal > 0
          ? Math.min(roundMoney((discountAmount * net) / subtotal), remainingDiscount)
          : 0;
    remainingDiscount = roundMoney(remainingDiscount - allocatedDiscount);
    const taxable = Math.max(0, net - allocatedDiscount);
    taxableAmounts.push(taxable);
    const lineTax =
      taxMode === "assujetti"
        ? roundMoney((taxable * Number(line.taxRate || 0)) / 100)
        : 0;
    taxAmount = roundMoney(taxAmount + lineTax);
    lineTotal = roundMoney(lineTotal + taxable + lineTax);
  });

  const stampAmount = Number(stamp || 0);
  return {
    subtotal,
    discountPercent,
    discountAmount,
    taxAmount,
    stampAmount,
    total: roundMoney(lineTotal + stampAmount),
    taxableAmounts,
  };
}

export function SalesWorkspace(props: {
  token: string;
  shopId: string;
  products: Product[];
  locations: Location[];
  balances: Balance[];
  onInventoryChanged: () => Promise<void>;
}) {
  const [kind, setKind] = useState<DocumentKind>("sale");
  const [taxMode, setTaxMode] = useState<TaxMode>("assujetti");
  const [settlementMethod, setSettlementMethod] = useState<SettlementMethod>("unpaid");
  const [saleDiscount, setSaleDiscount] = useState("0");
  const [quoteDiscount, setQuoteDiscount] = useState("0");
  const [stamp, setStamp] = useState("0");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [search, setSearch] = useState("");
  const [customers, setCustomers] = useState<Party[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [showCustomerForm, setShowCustomerForm] = useState(false);
  const [customerDraft, setCustomerDraft] = useState<CustomerDraft>(EMPTY_CUSTOMER);
  const [documents, setDocuments] = useState<BusinessDocument[]>([]);
  const [draftIds, setDraftIds] = useState<Record<DocumentKind, string | null>>({
    sale: null,
    quote: null,
  });
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refreshRecords = useCallback(async () => {
    const query = `?shop_id=${encodeURIComponent(props.shopId)}`;
    const [partyResponse, saleResponse, quoteResponse] = await Promise.all([
      api<Party[]>(`/parties${query}&party_type=customer`, props.token),
      api<BusinessDocument[]>(`/documents${query}&document_type=sale&limit=100`, props.token),
      api<BusinessDocument[]>(`/documents${query}&document_type=quote&limit=100`, props.token),
    ]);
    setCustomers(partyResponse);
    setDocuments([...saleResponse, ...quoteResponse].sort(
      (left, right) => right.document_date.localeCompare(left.document_date),
    ));
  }, [props.shopId, props.token]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    refreshRecords()
      .catch((reason) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load sales.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshRecords]);

  const matchingProducts = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return props.products
      .filter((product) => product.is_active)
      .filter((product) =>
        !term ||
        `${product.internal_reference} ${product.designation} ${product.brand_name ?? ""}`
          .toLocaleLowerCase()
          .includes(term),
      )
      .slice(0, 30);
  }, [props.products, search]);

  const selectedCustomer = customers.find((customer) => customer.id === selectedCustomerId);
  const discountText = kind === "sale" ? saleDiscount : quoteDiscount;
  const totals = documentTotals(cart, taxMode, discountText, stamp);
  const pricingSafety = profitSafety(
    cart,
    props.products,
    totals.discountPercent,
    totals.taxableAmounts,
  );
  const profitWarning = !Number.isFinite(totals.discountPercent)
    ? "Enter a valid remise percentage."
    : pricingSafety.missingCosts.length
    ? `Purchase cost is unknown for ${pricingSafety.missingCosts.join(", ")}. No remise is allowed until those costs are recorded; the 10% profit cannot be verified.`
    : pricingSafety.belowMinimum.length
      ? `Raise the price or reduce the remise for ${pricingSafety.belowMinimum.join(", ")} to preserve at least 10% profit.`
      : totals.discountPercent > pricingSafety.maxDiscountPercent
        ? `Maximum safe remise for these products is ${pricingSafety.maxDiscountPercent}%.`
        : "";

  function availableLocations(productId: string) {
    return props.balances.filter(
      (balance) => balance.product_id === productId && Number(balance.quantity) > 0,
    );
  }

  function addProduct(product: Product) {
    const existing = cart.find((line) => line.productId === product.id);
    if (existing) {
      setCart((current) =>
        current.map((line) =>
          line.productId === product.id
            ? { ...line, quantity: String(Number(line.quantity) + 1) }
            : line,
        ),
      );
      return;
    }
    const location =
      availableLocations(product.id)[0]?.location_id ?? props.locations[0]?.id ?? "";
    setCart((current) => [
      ...current,
      {
        productId: product.id,
        quantity: "1",
        unitPrice: catalogPrice(product, taxMode),
        taxRate: product.sale_tax_rate ?? "19",
        locationId: location,
        usesCatalogPrice: true,
      },
    ]);
  }

  function updateLine(
    productId: string,
    field: Exclude<keyof CartLine, "usesCatalogPrice">,
    value: string,
  ) {
    setCart((current) =>
      current.map((line) =>
        line.productId === productId
          ? {
              ...line,
              [field]: value,
              ...(field === "unitPrice" ? { usesCatalogPrice: false } : {}),
            }
          : line,
      ),
    );
  }

  function changeTaxMode(nextMode: TaxMode) {
    setTaxMode(nextMode);
    setCart((current) =>
      current.map((line) => {
        if (!line.usesCatalogPrice) return line;
        const product = props.products.find((item) => item.id === line.productId);
        return product ? { ...line, unitPrice: catalogPrice(product, nextMode) } : line;
      }),
    );
  }

  async function createCustomer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const customer = await api<Party>(
        `/parties?shop_id=${encodeURIComponent(props.shopId)}`,
        props.token,
        {
          method: "POST",
          body: JSON.stringify({
            party_type: "customer",
            ...customerDraft,
            legal_name: customerDraft.legal_name || null,
            tax_identifier: customerDraft.tax_identifier || null,
            phone: customerDraft.phone || null,
            email: customerDraft.email || null,
            address: customerDraft.address || null,
          }),
        },
      );
      setCustomers((current) =>
        [...current, customer].sort((left, right) =>
          left.display_name.localeCompare(right.display_name),
        ),
      );
      setSelectedCustomerId(customer.id);
      setCustomerDraft(EMPTY_CUSTOMER);
      setShowCustomerForm(false);
      setNotice("Customer details saved.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save customer.");
    } finally {
      setBusy(false);
    }
  }

  async function submitDocument() {
    setError("");
    setNotice("");
    if (cart.length === 0) {
      setError("Add at least one product before validating this document.");
      return;
    }
    if (kind === "quote" && !selectedCustomerId) {
      setError("Select or add a customer for a quote.");
      return;
    }
    if (
      cart.some(
        (line) =>
          !Number.isFinite(Number(line.quantity)) ||
          Number(line.quantity) <= 0 ||
          !Number.isFinite(Number(line.unitPrice)) ||
          Number(line.unitPrice) < 0 ||
          !line.locationId,
      )
    ) {
      setError("Check each line's quantity, price, and stock location.");
      return;
    }
    if (
      taxMode === "assujetti" &&
      cart.some(
        (line) =>
          !Number.isFinite(Number(line.taxRate)) ||
          Number(line.taxRate) < 0 ||
          Number(line.taxRate) > 100,
      )
    ) {
      setError("Each TVA rate must be between 0 and 100.");
      return;
    }
    if (kind === "quote" && (!Number.isFinite(Number(quoteDiscount)) ||
        Number(quoteDiscount) < 0 || Number(quoteDiscount) > 100)) {
      setError("Quote discount must be between 0 and 100.");
      return;
    }
    if (
    kind === "sale" && (!Number.isFinite(Number(saleDiscount)) ||
      Number(saleDiscount) < 0 || Number(saleDiscount) > 100)
    ) {
    setError("Sale remise must be between 0 and 100.");
    return;
    }
    if (!pricingSafety.safe) {
    setError(profitWarning || "This document would not preserve the 10% minimum profit.");
    return;
    }
    if (!Number.isFinite(Number(stamp)) || Number(stamp) < 0) {
      setError("Fiscal stamp must be a non-negative amount.");
      return;
    }

    const payload = {
      shop_id: props.shopId,
      document_type: kind,
      tax_mode: taxMode,
      settlement_method:
        kind === "sale" && settlementMethod !== "unpaid" ? settlementMethod : null,
      third_party_id: selectedCustomerId || null,
      currency: "TND",
      discount_percent: discountText,
      stamp_amount: stamp || "0",
      lines: cart.map((line) => ({
        product_id: line.productId,
        quantity: line.quantity,
        unit_price: line.unitPrice,
        tax_rate: taxMode === "assujetti" ? line.taxRate : "0",
        source_location_id: line.locationId,
        destination_location_id: null,
      })),
    };

    setBusy(true);
    try {
      const draftId = draftIds[kind];
      const saved = await api<BusinessDocument>(
        draftId ? `/documents/${draftId}` : "/documents",
        props.token,
        {
          method: draftId ? "PUT" : "POST",
          body: JSON.stringify(payload),
        },
      );
      setDraftIds((current) => ({ ...current, [kind]: saved.id }));
      const validated = await api<BusinessDocument>(
        `/documents/${saved.id}/validate?shop_id=${encodeURIComponent(props.shopId)}`,
        props.token,
        { method: "POST" },
      );
      setDraftIds((current) => ({ ...current, [kind]: null }));
      setCart([]);
      setSelectedCustomerId("");
      setSaleDiscount("0");
      setQuoteDiscount("0");
      setStamp("0");
      await Promise.all([refreshRecords(), props.onInventoryChanged()]);
      try {
        await downloadPdf(
          `/documents/${validated.id}/pdf?shop_id=${encodeURIComponent(props.shopId)}`,
          props.token,
          `${validated.document_number ?? kind}.pdf`,
        );
        setNotice(`${validated.document_number} validated; PDF downloaded.`);
      } catch (reason) {
        setError(
          `${validated.document_number} was validated, but its PDF could not be downloaded: ${
            reason instanceof Error ? reason.message : "PDF export failed."
          }`,
        );
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not validate document.");
      try {
        await refreshRecords();
      } catch {
        // Keep the original validation error visible.
      }
    } finally {
      setBusy(false);
    }
  }

  async function reprint(document: BusinessDocument) {
    setError("");
    setNotice("");
    try {
      await downloadPdf(
        `/documents/${document.id}/pdf?shop_id=${encodeURIComponent(props.shopId)}`,
        props.token,
        `${document.document_number ?? document.document_type}.pdf`,
      );
      setNotice(
        document.document_type === "sale"
          ? "Invoice PDF downloaded. Re-exports are marked DUPLICATA."
          : "Document PDF downloaded.",
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not download PDF.");
    }
  }

  function resumeDraft(document: BusinessDocument) {
    const documentKind: DocumentKind =
      document.document_type === "quote" ? "quote" : "sale";
    const paymentMethods: SettlementMethod[] = [
      "cash",
      "card",
      "bank_transfer",
      "cheque",
      "other",
    ];
    setKind(documentKind);
    setTaxMode(document.tax_mode);
    setSettlementMethod(
      paymentMethods.includes(document.settlement_method as SettlementMethod)
        ? (document.settlement_method as SettlementMethod)
        : "unpaid",
    );
    setSelectedCustomerId(document.third_party_id ?? "");
    setQuoteDiscount(document.discount_percent);
    setSaleDiscount(document.discount_percent);
    setStamp(document.stamp_amount);
    setCart(
      document.lines.map((line) => ({
        productId: line.product_id,
        quantity: line.quantity,
        unitPrice: line.unit_price,
        taxRate: line.tax_rate,
        locationId: line.source_location_id ?? "",
        usesCatalogPrice: false,
      })),
    );
    setDraftIds((current) => ({ ...current, [documentKind]: document.id }));
    setNotice(`${document.document_type === "quote" ? "Quote" : "Invoice"} draft loaded.`);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const customerById = new Map(customers.map((customer) => [customer.id, customer]));
  const visibleDocuments = documents.slice(0, 30);

  return (
    <div className="sales-workspace">
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {notice && <div className="alert alert-success" role="status">{notice}</div>}
      <div className="sales-tabs" role="tablist" aria-label="Commercial document type">
        <button
          className={kind === "sale" ? "selected" : ""}
          role="tab"
          aria-selected={kind === "sale"}
          onClick={() => setKind("sale")}
          type="button"
        >
          Facture
        </button>
        <button
          className={kind === "quote" ? "selected" : ""}
          role="tab"
          aria-selected={kind === "quote"}
          onClick={() => setKind("quote")}
          type="button"
        >
          Devis
        </button>
      </div>

      <div className="sales-layout">
        <section className="panel sales-catalog">
          <div className="panel-heading">
            <div>
              <h2>Select parts</h2>
              <p>Search by reference or designation, then add each item to the document.</p>
            </div>
          </div>
          <label className="search-box">
            <span aria-hidden="true">⌕</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search reference, product, or brand..."
              aria-label="Search products"
            />
          </label>
          {matchingProducts.length === 0 ? (
            <div className="empty-state"><strong>No matching products</strong></div>
          ) : (
            <div className="sales-product-list">
              {matchingProducts.map((product) => {
                const stockLocations = availableLocations(product.id);
                const available = stockLocations.reduce(
                  (sum, balance) => sum + Number(balance.quantity),
                  0,
                );
                const outOfStock = available <= 0;
                return (
                  <div className="sales-product-row" key={product.id}>
                    <div className="sales-product-info">
                      <strong>{product.internal_reference}</strong>
                      <span>{product.designation}</span>
                      <small>
                        {outOfStock
                          ? "No stock recorded"
                          : `${quantityFormat.format(available)} ${product.unit_code ?? ""} available`}
                        {" · "}
                        {catalogPrice(product, taxMode) === ""
                          ? "Price required"
                          : `${money(Number(catalogPrice(product, taxMode)))} ${taxMode === "assujetti" ? "HT" : "TTC"} default`}
                        {" · "}
                        {product.purchase_price === null
                          ? "Purchase cost missing"
                          : `Cost ${money(Number(product.purchase_price))}`}
                      </small>
                    </div>
                    <button
                      className="button button-outline button-small"
                      type="button"
                      onClick={() => addProduct(product)}
                      disabled={busy}
                      aria-label={`Add ${product.internal_reference} to ${kind === "sale" ? "invoice" : "quote"}`}
                    >
                      Add
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="panel sales-document">
          <div className="panel-heading">
            <div>
              <h2>{kind === "sale" ? "Prepare invoice" : "Prepare quote"}</h2>
              <p>
                {kind === "sale"
                  ? "Choose customer, tax regime, payment, and remise before issuing."
                  : "Choose the remise for this quote; quotes do not post stock or payments."}
              </p>
            </div>
          </div>

          <div className="sales-document-fields">
            <label>
              Customer
              <select
                value={selectedCustomerId}
                onChange={(event) => setSelectedCustomerId(event.target.value)}
              >
                {kind === "sale" && <option value="">Walk-in customer</option>}
                {kind === "quote" && <option value="">Select a customer</option>}
                {customers.map((customer) => (
                  <option value={customer.id} key={customer.id}>
                    {customer.display_name}
                    {customer.tax_identifier ? ` — ${customer.tax_identifier}` : ""}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="text-button customer-add-button"
              onClick={() => setShowCustomerForm((shown) => !shown)}
            >
              {showCustomerForm ? "Cancel new customer" : "＋ Add customer"}
            </button>
          </div>

          {selectedCustomer && (
            <div className="customer-summary">
              <strong>{selectedCustomer.legal_name || selectedCustomer.display_name}</strong>
              {selectedCustomer.tax_identifier && <span>Fiscal ID: {selectedCustomer.tax_identifier}</span>}
              {selectedCustomer.phone && <span>{selectedCustomer.phone}</span>}
              {selectedCustomer.email && <span>{selectedCustomer.email}</span>}
              {selectedCustomer.address && <span>{selectedCustomer.address}</span>}
            </div>
          )}

          {showCustomerForm && (
            <form className="customer-create-form" onSubmit={createCustomer}>
              <h3>Customer details</h3>
              <label>Display name<input required maxLength={200} value={customerDraft.display_name} onChange={(event) => setCustomerDraft({ ...customerDraft, display_name: event.target.value })} /></label>
              <label>Legal name<input maxLength={240} value={customerDraft.legal_name} onChange={(event) => setCustomerDraft({ ...customerDraft, legal_name: event.target.value })} /></label>
              <label>Fiscal ID<input maxLength={120} value={customerDraft.tax_identifier} onChange={(event) => setCustomerDraft({ ...customerDraft, tax_identifier: event.target.value })} /></label>
              <label>Phone<input maxLength={80} value={customerDraft.phone} onChange={(event) => setCustomerDraft({ ...customerDraft, phone: event.target.value })} /></label>
              <label>Email<input type="email" maxLength={240} value={customerDraft.email} onChange={(event) => setCustomerDraft({ ...customerDraft, email: event.target.value })} /></label>
              <label>Address<textarea maxLength={1000} rows={2} value={customerDraft.address} onChange={(event) => setCustomerDraft({ ...customerDraft, address: event.target.value })} /></label>
              <button className="button button-outline button-small" type="submit" disabled={busy}>Save customer details</button>
            </form>
          )}

          <div className="sales-tax-controls">
            <fieldset>
              <legend>TVA regime for this document</legend>
              <label>
                <input
                  type="radio"
                  name="tax-mode"
                  checked={taxMode === "assujetti"}
                  onChange={() => changeTaxMode("assujetti")}
                />
                Assujetti — prices entered HT
              </label>
              <label>
                <input
                  type="radio"
                  name="tax-mode"
                  checked={taxMode === "non_assujetti"}
                  onChange={() => changeTaxMode("non_assujetti")}
                />
                Non assujetti — prices entered TTC
              </label>
            </fieldset>
            {kind === "sale" && (
              <label>
                Settlement
                <select
                  value={settlementMethod}
                  onChange={(event) => setSettlementMethod(event.target.value as SettlementMethod)}
                >
                  <option value="unpaid">Not paid / on account</option>
                  <option value="cash">Espèces — paid in full</option>
                  <option value="card">Card — paid in full</option>
                  <option value="bank_transfer">Bank transfer — paid in full</option>
                  <option value="cheque">Cheque — paid in full</option>
                  <option value="other">Other method — paid in full</option>
                </select>
                <small>Payment method is independent of the remise.</small>
              </label>
            )}
            <label>
              Remise (%)
              <input
                type="number"
                min="0"
                max={pricingSafety.maxDiscountPercent}
                step="0.01"
                value={discountText}
                onChange={(event) =>
                  kind === "sale"
                    ? setSaleDiscount(event.target.value)
                    : setQuoteDiscount(event.target.value)
                }
              />
              <small>Maximum safe remise for selected lines: {pricingSafety.maxDiscountPercent}%.</small>
            </label>
          </div>
          {cart.length > 0 && (
            <div className={`sales-profit-status ${pricingSafety.verified && pricingSafety.safe ? "safe" : "warning"}`} role={pricingSafety.verified && pricingSafety.safe ? "status" : "alert"}>
              {pricingSafety.verified && pricingSafety.safe
                ? `Minimum 10% profit protected. Current prices permit up to ${pricingSafety.maxDiscountPercent}% remise.`
                : profitWarning}
            </div>
          )}

          <div className="table-scroll sales-cart-scroll">
            {cart.length === 0 ? (
              <div className="sales-cart-empty">Choose products to start this document.</div>
            ) : (
              <table className="sales-cart">
                <thead>
                  <tr>
                    <th>Part</th><th>Qty</th><th>{taxMode === "assujetti" ? "Unit HT" : "Unit TTC"}</th>
                    {taxMode === "assujetti" && <th>TVA %</th>}
                    <th>Location</th><th></th>
                  </tr>
                </thead>
                <tbody>
                  {cart.map((line) => {
                    const product = props.products.find((item) => item.id === line.productId);
                    const stockLocations =
                      kind === "sale"
                        ? availableLocations(line.productId)
                        : props.locations.map((location) => ({
                            location_id: location.id,
                            location_code: location.location_code,
                            location_name: location.name,
                            quantity: "",
                          }));
                    return (
                      <tr key={line.productId}>
                        <td>
                          <strong>{product?.internal_reference}</strong>
                          <span className="cell-subtitle">{product?.designation}</span>
                        </td>
                        <td><input aria-label="Quantity" type="number" min="0.001" step="0.001" value={line.quantity} onChange={(event) => updateLine(line.productId, "quantity", event.target.value)} /></td>
                        <td><input aria-label="Unit price" type="number" min="0" step="0.001" value={line.unitPrice} onChange={(event) => updateLine(line.productId, "unitPrice", event.target.value)} /></td>
                        {taxMode === "assujetti" && (
                          <td><input aria-label="TVA rate" type="number" min="0" max="100" step="0.01" value={line.taxRate} onChange={(event) => updateLine(line.productId, "taxRate", event.target.value)} /></td>
                        )}
                        <td>
                          <select aria-label="Stock location" value={line.locationId} onChange={(event) => updateLine(line.productId, "locationId", event.target.value)}>
                            {stockLocations.map((location) => (
                              <option key={location.location_id} value={location.location_id}>
                                {location.location_code}
                                {location.quantity ? ` · ${quantityFormat.format(Number(location.quantity))} available` : ""}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td><button className="icon-button" type="button" aria-label="Remove item" onClick={() => setCart((current) => current.filter((item) => item.productId !== line.productId))}>×</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>

          <div className="sales-document-bottom">
            <label>
              Fiscal stamp (TND)
              <input type="number" min="0" step="0.001" value={stamp} onChange={(event) => setStamp(event.target.value)} />
            </label>
            <div className="sales-totals" aria-live="polite">
              {taxMode === "assujetti" && <div><span>Brut HT</span><strong>{money(totals.subtotal)}</strong></div>}
              {totals.discountAmount > 0 && <div><span>Remise {totals.discountPercent}%</span><strong>−{money(totals.discountAmount)}</strong></div>}
              {taxMode === "assujetti" && <div><span>Total TVA</span><strong>{money(totals.taxAmount)}</strong></div>}
              {totals.stampAmount > 0 && <div><span>Timbre fiscal</span><strong>{money(totals.stampAmount)}</strong></div>}
              <div className="sales-grand-total"><span>Total TTC</span><strong>{money(totals.total)}</strong></div>
            </div>
          </div>
          {draftIds[kind] && <p className="sales-draft-note">An unvalidated draft is retained. Fix the issue and try again; it will be updated.</p>}
          <div className="sales-issue-actions">
            <p className="muted">
              {kind === "sale"
                ? "Validation posts stock, assigns the invoice number, and records the selected payment."
                : "Validation assigns the quote number without changing stock or creating a payment."}
            </p>
            <button className="button button-primary" type="button" onClick={submitDocument} disabled={busy || loading || cart.length === 0 || !pricingSafety.safe}>
              {busy ? "Processing..." : kind === "sale" ? "Validate invoice & download PDF" : "Validate quote & download PDF"}
            </button>
          </div>
        </section>
      </div>

      <section className="panel sales-history">
        <div className="panel-heading">
          <div><h2>Recent invoices and quotes</h2><p>Re-exporting a validated invoice creates a DUPLICATA copy.</p></div>
        </div>
        {loading ? (
          <p className="muted">Loading commercial documents...</p>
        ) : visibleDocuments.length === 0 ? (
          <div className="empty-state"><strong>No documents yet</strong><p>Validated invoices and quotes will appear here.</p></div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead><tr><th>Document</th><th>Customer</th><th>Tax mode</th><th>Status</th><th>Total</th><th></th></tr></thead>
              <tbody>
                {visibleDocuments.map((document) => (
                  <tr key={document.id}>
                    <td><strong>{document.document_number ?? "Draft"}</strong><span className="cell-subtitle">{document.document_type === "sale" ? "Facture" : "Devis"} · {new Date(document.document_date).toLocaleDateString()}</span></td>
                    <td>{document.third_party_id ? customerById.get(document.third_party_id)?.display_name ?? "Customer" : "Walk-in"}</td>
                    <td>{document.tax_mode === "assujetti" ? "Assujetti" : "Non assujetti"}</td>
                    <td>{document.status === "validated" ? document.payment_status : document.status}</td>
                    <td className="quantity">{money(Number(document.total_amount))}</td>
                    <td className="align-right">
                      {document.status === "validated" && (
                        <button className="button button-outline button-small" type="button" onClick={() => reprint(document)}>
                          Print PDF
                        </button>
                      )}
                      {document.status === "draft" && (
                        <button className="button button-outline button-small" type="button" onClick={() => resumeDraft(document)}>
                          Continue draft
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
