import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { SalesWorkspace } from "./SalesWorkspace";
import {
  api,
  Balance,
  Brand,
  Location,
  Login,
  Movement,
  ProductFitment,
  Product,
  Unit,
  User,
  Vehicle,
} from "./api";

type View = "overview" | "products" | "stock" | "activity" | "accounts" | "sales";

const numberFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 });
const priceFormat = new Intl.NumberFormat("fr-TN", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});
const transactionLabels: Record<string, string> = {
  initial_stock: "Opening stock",
  receipt: "Stock received",
  issue: "Stock issued",
  adjustment: "Adjustment",
  transfer: "Transfer",
};

function App() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [shopId, setShopId] = useState<string | null>(null);
  const [view, setView] = useState<View>("overview");
  const [products, setProducts] = useState<Product[]>([]);
  const [brands, setBrands] = useState<Brand[]>([]);
  const [balances, setBalances] = useState<Balance[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [movements, setMovements] = useState<Movement[]>([]);
  const [units, setUnits] = useState<Unit[]>([]);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showAdminPasswordReset, setShowAdminPasswordReset] = useState(false);
  const [showProduct, setShowProduct] = useState(false);
  const [editingProduct, setEditingProduct] = useState<Product | null>(null);
  const [fitmentProduct, setFitmentProduct] = useState<Product | null>(null);
  const [showLocation, setShowLocation] = useState(false);
  const [showMovement, setShowMovement] = useState(false);
  const [movementProductId, setMovementProductId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token || !shopId) return;
    setError("");
    try {
      const query = `?shop_id=${encodeURIComponent(shopId)}`;
      const [productResponse, locationResponse, balanceResponse, movementResponse, unitResponse, brandResponse] =
        await Promise.all([
          api<{ items: Product[]; total: number }>(
            `/products${query}&limit=200`,
            token,
          ),
          api<Location[]>(`/locations${query}`, token),
          api<Balance[]>(`/inventory/balances${query}`, token),
          api<Movement[]>(`/inventory/movements${query}&limit=100`, token),
          api<Unit[]>("/units", token),
          api<Brand[]>(`/brands${query}`, token),
        ]);
      setProducts(productResponse.items);
      setLocations(locationResponse);
      setBalances(balanceResponse);
      setMovements(movementResponse);
      setUnits(unitResponse);
      setBrands(brandResponse);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load inventory.");
    }
  }, [shopId, token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const visibleProducts = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase();
    if (!needle) return products;
    return products.filter((product) =>
      `${product.internal_reference} ${product.designation} ${product.brand_name ?? ""}`
        .toLocaleLowerCase()
        .includes(needle),
    );
  }, [products, search]);

  const totalUnits = balances.reduce((sum, balance) => sum + Number(balance.quantity), 0);
  const lowStock = products.filter(
    (product) =>
      product.minimum_stock !== null &&
      Number(product.stock_quantity) <= Number(product.minimum_stock),
  ).length;

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      const result = await api<Login>("/auth/login", null, {
        method: "POST",
        body: JSON.stringify({
          username: form.get("username"),
          password: form.get("password"),
        }),
      });
      if (result.shops.length === 0) throw new Error("This user has no shop access.");
      setToken(result.access_token);
      setUser(result.user);
      setShopId(result.shops[0]);
      setView("overview");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAdminPasswordReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const form = new FormData(event.currentTarget);
    try {
      await api("/auth/admin-password-reset", null, {
        method: "POST",
        body: JSON.stringify({
          new_password: form.get("new_password"),
          confirm_password: form.get("confirm_password"),
        }),
      });
      setShowAdminPasswordReset(false);
      setNotice("Administrator password changed. Sign in with your new password.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Password reset failed.");
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    setToken(null);
    setUser(null);
    setShopId(null);
    setProducts([]);
    setBalances([]);
    setLocations([]);
    setMovements([]);
    setFitmentProduct(null);
  }

  if (!token || !user || !shopId) {
    return (
      <main className="login-page">
        <section className="login-card">
          <div className="brand-mark">A</div>
          <p className="eyebrow">AUTOMOTIVE MANAGEMENT SYSTEM</p>
          <h1>Parts, in order.</h1>
          {showAdminPasswordReset ? (
            <>
              <p className="muted">Set a new password for the local administrator account.</p>
              <form
                key="admin-password-reset"
                onSubmit={handleAdminPasswordReset}
                className="form-stack"
              >
                <label>
                  New password
                  <input
                    name="new_password"
                    type="password"
                    autoComplete="new-password"
                    minLength={11}
                    required
                  />
                </label>
                <label>
                  Confirm new password
                  <input
                    name="confirm_password"
                    type="password"
                    autoComplete="new-password"
                    minLength={11}
                    required
                  />
                </label>
                <p className="muted reset-warning">
                  Recovery is enabled only on this computer in local development.
                </p>
                {error && <p className="error-message" role="alert">{error}</p>}
                <button className="button button-primary" disabled={busy}>
                  {busy ? "Changing password..." : "Set new password"}
                </button>
                <button
                  className="text-button login-toggle"
                  type="button"
                  onClick={() => {
                    setShowAdminPasswordReset(false);
                    setError("");
                  }}
                >
                  Back to sign in
                </button>
              </form>
            </>
          ) : (
            <>
              <p className="muted">Sign in to your local inventory workspace.</p>
              <form key="sign-in" onSubmit={handleLogin} className="form-stack">
                <label>
                  Username
                  <input name="username" autoComplete="username" defaultValue="admin" required />
                </label>
                <label>
                  Password
                  <input
                    name="password"
                    type="password"
                    autoComplete="current-password"
                    required
                  />
                </label>
                {error && <p className="error-message" role="alert">{error}</p>}
                {notice && <p className="success-message" role="status">{notice}</p>}
                <button className="button button-primary" disabled={busy}>
                  {busy ? "Signing in..." : "Sign in"}
                </button>
                <button
                  className="text-button login-toggle"
                  type="button"
                  onClick={() => {
                    setShowAdminPasswordReset(true);
                    setError("");
                    setNotice("");
                  }}
                >
                  Reset local administrator password
                </button>
              </form>
            </>
          )}
          <p className="login-footnote">Local-first inventory · Secure shop access</p>
        </section>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <span className="brand-mark small">A</span>
          <span>AMS<span className="brand-dot">.</span></span>
        </div>
        <p className="nav-caption">WORKSPACE</p>
        <nav className="main-nav" aria-label="Main navigation">
          <NavButton active={view === "overview"} onClick={() => setView("overview")} icon="◫">
            Overview
          </NavButton>
          <NavButton active={view === "products"} onClick={() => setView("products")} icon="▤">
            Products
          </NavButton>
          <NavButton active={view === "stock"} onClick={() => setView("stock")} icon="▦">
            Stock & locations
          </NavButton>
          <NavButton active={view === "activity"} onClick={() => setView("activity")} icon="↗">
            Movement history
          </NavButton>
          <NavButton active={view === "sales"} onClick={() => setView("sales")} icon="▣">
            Sales & quotes
          </NavButton>
          {user.is_admin && (
            <NavButton active={view === "accounts"} onClick={() => setView("accounts")} icon="♙">
              User accounts
            </NavButton>
          )}
        </nav>
        <div className="sidebar-bottom">
          <div className="connection-state"><span /> Local database connected</div>
          <div className="user-card">
            <div className="avatar">{user.full_name.slice(0, 1).toUpperCase()}</div>
            <div className="user-meta">
              <strong>{user.full_name}</strong>
              <span>{user.is_admin ? "Administrator" : "Staff"}</span>
            </div>
            <button className="icon-button" title="Sign out" onClick={signOut}>↪</button>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span> {view === "sales" ? "Sales & quotes" : "Inventory"}
          </div>
          <div className="topbar-right">
            <span className="offline-pill"><span /> Local shop</span>
            <div className="date-label">{new Date().toLocaleDateString(undefined, {
              weekday: "short", day: "numeric", month: "short", year: "numeric",
            })}</div>
          </div>
        </header>

        <section className="page-wrap">
          <div className="page-heading">
            <div>
              <p className="eyebrow">INVENTORY MANAGEMENT</p>
              <h1>{viewTitle(view)}</h1>
              <p className="muted">
                {view === "sales"
                  ? "Prepare customer invoices and quotes, apply the selected tax treatment, and print."
                  : "A clear view of your products, stock and movements."}
              </p>
            </div>
            {view !== "sales" && (
              <div className="heading-actions">
                <button className="button button-outline" onClick={() => setShowLocation(true)}>
                  <span>＋</span> Add location
                </button>
                <button className="button button-primary" onClick={() => {
                  setMovementProductId(null);
                  setShowMovement(true);
                }}>
                  <span>⇄</span> Stock movement
                </button>
              </div>
            )}
          </div>

          {error && <div className="alert alert-error" role="alert">{error}</div>}
          {notice && <div className="alert alert-success" role="status">{notice}</div>}

          {(view === "overview" || view === "products") && (
            <section className="stats-grid" aria-label="Inventory summary">
              <StatCard label="Active products" value={products.length.toString()} note="In this shop catalog" icon="▤" />
              <StatCard label="Units in stock" value={numberFormat.format(totalUnits)} note="Across all locations" icon="▦" />
              <StatCard label="Storage locations" value={locations.length.toString()} note="Active locations" icon="⌖" />
              <StatCard label="Low stock items" value={lowStock.toString()} note="At or below minimum" icon="!" warning={lowStock > 0} />
            </section>
          )}

          {view === "overview" && (
            <div className="content-grid">
              <section className="panel product-panel">
                <PanelHeading
                  title="Product catalogue"
                  subtitle="Search and review your current parts."
                  action={<button className="button button-primary button-small" onClick={() => setShowProduct(true)}>＋ New product</button>}
                />
                <SearchBox value={search} onChange={setSearch} />
                <ProductTable
                  products={visibleProducts.slice(0, 6)}
                  balances={balances}
                  onSelect={() => setView("products")}
                  onEdit={setEditingProduct}
                  onManageFitments={setFitmentProduct}
                  onPlaceStock={(product) => {
                    setMovementProductId(product.id);
                    setShowMovement(true);
                  }}
                />
                <button className="text-button" onClick={() => setView("products")}>View all products <span>→</span></button>
              </section>
              <section className="panel activity-panel">
                <PanelHeading title="Recent movements" subtitle="Latest posted stock operations." />
                <MovementList movements={movements.slice(0, 6)} />
                <button className="text-button" onClick={() => setView("activity")}>View movement history <span>→</span></button>
              </section>
            </div>
          )}

          {view === "products" && (
            <section className="panel">
              <PanelHeading
                title="All products"
                subtitle={`${products.length} active catalogue items; maintain purchase and sale prices to protect the minimum profit.`}
                action={<button className="button button-primary button-small" onClick={() => setShowProduct(true)}>＋ New product</button>}
              />
              <SearchBox value={search} onChange={setSearch} />
              <ProductTable
                products={visibleProducts}
                balances={balances}
                onEdit={setEditingProduct}
                onManageFitments={setFitmentProduct}
                onPlaceStock={(product) => {
                  setMovementProductId(product.id);
                  setShowMovement(true);
                }}
              />
            </section>
          )}

          {view === "stock" && (
            <div className="content-grid stock-layout">
              <section className="panel">
                <PanelHeading title="Stock by location" subtitle="On-hand quantities grouped by storage location." />
                {balances.length === 0 ? <EmptyState title="No stock recorded" text="Add a location, create a product, then record opening stock." /> : (
                  <div className="table-scroll">
                    <table>
                      <thead><tr><th>Product</th><th>Location</th><th className="align-right">On hand</th><th className="align-right">Minimum</th></tr></thead>
                      <tbody>{balances.map((balance) => (
                        <tr key={`${balance.product_id}-${balance.location_id}`}>
                          <td><strong>{balance.product_reference}</strong><span className="cell-subtitle">{balance.product_designation}</span></td>
                          <td><span className="location-tag">{balance.location_code}</span> {balance.location_name}</td>
                          <td className="align-right quantity">{numberFormat.format(Number(balance.quantity))}</td>
                          <td className="align-right muted">{balance.minimum_stock === null ? "—" : numberFormat.format(Number(balance.minimum_stock))}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                )}
              </section>
              <section className="panel location-panel">
                <PanelHeading title="Locations" subtitle="Your shop storage structure." action={<button className="icon-button" onClick={() => setShowLocation(true)} title="Add location">＋</button>} />
                {locations.length === 0 ? <EmptyState title="No locations yet" text="Create a shelf, area, or bin to place stock." /> : (
                  <div className="location-list">{locations.map((location) => (
                    <div className="location-row" key={location.id}>
                      <span className="location-symbol">⌖</span>
                      <div><strong>{location.location_code}</strong><span>{location.name}</span></div>
                      <span className="type-chip">{location.location_type}</span>
                    </div>
                  ))}</div>
                )}
              </section>
            </div>
          )}

          {view === "activity" && (
            <section className="panel">
              <PanelHeading title="Movement history" subtitle="Immutable record of posted inventory operations." />
              <MovementList movements={movements} expanded />
            </section>
          )}

          {view === "accounts" && user.is_admin && (
            <section className="panel">
              <PanelHeading
                title="Create a staff account"
                subtitle="New accounts receive standard inventory access for this shop. Only administrators can create accounts."
              />
              <AccountForm
                token={token}
                shopId={shopId}
                onSaved={() => {
                  setNotice("Staff account created.");
                }}
              />
            </section>
          )}

          {view === "sales" && (
            <SalesWorkspace
              token={token}
              shopId={shopId}
              products={products}
              locations={locations}
              balances={balances}
              onInventoryChanged={loadData}
            />
          )}

          <footer className="page-footer">
            <span>AMS <span className="brand-dot">.</span> Inventory prototype</span>
            <span>Stock changes are recorded as transactions.</span>
          </footer>
        </section>
      </main>

      {showProduct && <Modal title="Create product" onClose={() => setShowProduct(false)}>
        <ProductForm
          token={token}
          shopId={shopId}
          units={units}
          brands={brands}
          onBrandCreated={(brand) => setBrands((current) => [...current, brand].sort((a, b) => a.name.localeCompare(b.name)))}
          onSaved={async () => {
            setShowProduct(false);
            setNotice("Product added to the catalogue.");
            await loadData();
          }}
        />
      </Modal>}
      {editingProduct && <Modal title={`Edit product · ${editingProduct.internal_reference}`} onClose={() => setEditingProduct(null)}>
        <ProductPriceForm
          token={token}
          shopId={shopId}
          product={editingProduct}
          brands={brands}
          onBrandCreated={(brand) => setBrands((current) => [...current, brand].sort((a, b) => a.name.localeCompare(b.name)))}
          onSaved={async () => {
            setEditingProduct(null);
            setNotice("Product details and prices updated.");
            await loadData();
          }}
        />
      </Modal>}
      {fitmentProduct && <Modal
        title={`Vehicle compatibility · ${fitmentProduct.internal_reference}`}
        wide
        onClose={() => setFitmentProduct(null)}
      >
        <ProductFitmentManager
          token={token}
          shopId={shopId}
          product={fitmentProduct}
          onChanged={async () => {
            await loadData();
            setNotice("Vehicle compatibility updated.");
          }}
        />
      </Modal>}
      {showLocation && <Modal title="Add storage location" onClose={() => setShowLocation(false)}>
        <LocationForm
          token={token}
          shopId={shopId}
          onSaved={async () => {
            setShowLocation(false);
            setNotice("Storage location created.");
            await loadData();
          }}
        />
      </Modal>}
      {showMovement && <Modal title={movementProductId ? "Place stock for product" : "Record stock movement"} onClose={() => {
        setShowMovement(false);
        setMovementProductId(null);
      }}>
        <MovementForm
          token={token}
          shopId={shopId}
          products={products}
          locations={locations}
          initialProductId={movementProductId ?? undefined}
          onSaved={async () => {
            setShowMovement(false);
            setMovementProductId(null);
            setNotice("Inventory transaction posted.");
            await loadData();
          }}
        />
      </Modal>}
    </div>
  );
}

function viewTitle(view: View) {
  return {
    overview: "Inventory overview",
    products: "Products",
    stock: "Stock & locations",
    activity: "Movement history",
    accounts: "User accounts",
    sales: "Sales & quotes",
  }[view];
}

function NavButton(props: { active: boolean; icon: string; onClick: () => void; children: string }) {
  return <button className={`nav-item ${props.active ? "active" : ""}`} onClick={props.onClick}>
    <span className="nav-icon">{props.icon}</span>{props.children}
  </button>;
}

function StatCard(props: { label: string; value: string; note: string; icon: string; warning?: boolean }) {
  return <article className={`stat-card ${props.warning ? "stat-warning" : ""}`}>
    <div className="stat-top"><span>{props.label}</span><span className="stat-icon">{props.icon}</span></div>
    <strong>{props.value}</strong>
    <span className="stat-note">{props.note}</span>
  </article>;
}

function PanelHeading(props: { title: string; subtitle: string; action?: ReactNode }) {
  return <div className="panel-heading">
    <div><h2>{props.title}</h2><p>{props.subtitle}</p></div>
    {props.action}
  </div>;
}

function SearchBox(props: { value: string; onChange: (value: string) => void }) {
  return <label className="search-box">
    <span aria-hidden="true">⌕</span>
    <input value={props.value} onChange={(event) => props.onChange(event.target.value)} placeholder="Search reference, product, or brand..." />
    <kbd>⌘ K</kbd>
  </label>;
}

function ProductTable(props: {
  products: Product[];
  balances: Balance[];
  onSelect?: () => void;
  onEdit?: (product: Product) => void;
  onManageFitments?: (product: Product) => void;
  onPlaceStock?: (product: Product) => void;
}) {
  if (props.products.length === 0) return <EmptyState title="No products found" text="Try another search or add your first product." />;
  return <div className="table-scroll">
    <table>
      <thead><tr><th>Product</th><th>Brand</th><th>Locations</th><th className="align-right">Purchase (TND)</th><th className="align-right">Sale HT / TTC (TND)</th><th className="align-right">Available</th><th>Status</th>{(props.onEdit || props.onManageFitments || props.onPlaceStock) && <th></th>}</tr></thead>
      <tbody>{props.products.map((product) => {
        const low = product.minimum_stock !== null && Number(product.stock_quantity) <= Number(product.minimum_stock);
        const placements = props.balances.filter((balance) => balance.product_id === product.id && Number(balance.quantity) > 0);
        return <tr key={product.id} onClick={props.onSelect} className={props.onSelect ? "clickable-row" : ""}>
          <td><strong>{product.internal_reference}</strong><span className="cell-subtitle">{product.designation}</span>{product.description && <span className="cell-subtitle product-description" title={product.description}>{product.description}</span>}{product.vehicle_summaries.slice(0, 2).map((summary) => <span className="cell-subtitle fitment-summary" key={summary}>Fits {summary}</span>)}{product.vehicle_summaries.length > 2 && <span className="cell-subtitle fitment-summary">+{product.vehicle_summaries.length - 2} more vehicles</span>}</td>
          <td>{product.brand_name ?? <span className="muted">—</span>}</td>
          <td>{placements.length ? placements.map((placement) => <span className="product-placement" key={placement.location_id}>{placement.location_code} · {numberFormat.format(Number(placement.quantity))}</span>) : <span className="muted">Not placed</span>}</td>
          <td className="align-right quantity">{product.purchase_price === null ? <span className="status-low">Not set</span> : priceFormat.format(Number(product.purchase_price))}</td>
          <td className="align-right quantity">
            {product.sale_price === null ? "—" : `${priceFormat.format(Number(product.sale_price))} HT`}
            {product.sale_price_ttc !== null && <span className="cell-subtitle">{priceFormat.format(Number(product.sale_price_ttc))} TTC</span>}
          </td>
          <td className="align-right quantity">{numberFormat.format(Number(product.stock_quantity))} <span className="unit-label">{product.unit_code}</span></td>
          <td><span className={`status-pill ${low ? "status-low" : "status-active"}`}><span />{low ? "Low stock" : "In stock"}</span></td>
          {(props.onEdit || props.onManageFitments || props.onPlaceStock) && <td className="align-right product-row-actions">
            {props.onEdit && <button className="button button-outline button-small" type="button" onClick={(event) => {
              event.stopPropagation();
              props.onEdit?.(product);
            }}>Edit product</button>}
            {props.onManageFitments && <button className="button button-outline button-small" type="button" onClick={(event) => {
              event.stopPropagation();
              props.onManageFitments?.(product);
            }}>Vehicles</button>}
            {props.onPlaceStock && <button className="button button-outline button-small" type="button" onClick={(event) => {
              event.stopPropagation();
              props.onPlaceStock?.(product);
            }}>Place stock</button>}
          </td>}
        </tr>;
      })}</tbody>
    </table>
  </div>;
}

function ProductFitmentManager(props: {
  token: string;
  shopId: string;
  product: Product;
  onChanged: () => Promise<void>;
}) {
  const [fitments, setFitments] = useState<ProductFitment[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [selectedVehicleId, setSelectedVehicleId] = useState("");
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    api<ProductFitment[]>(
      `/products/${props.product.id}/fitments?shop_id=${encodeURIComponent(props.shopId)}`,
      props.token,
    )
      .then((result) => {
        if (active) setFitments(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load vehicle fitments.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [props.product.id, props.shopId, props.token, revision]);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      const query = new URLSearchParams({
        shop_id: props.shopId,
        limit: "100",
      });
      if (vehicleSearch.trim()) query.set("search", vehicleSearch.trim());
      api<Vehicle[]>(`/vehicles?${query}`, props.token)
        .then((result) => {
          if (!active) return;
          setVehicles(result);
          if (selectedVehicleId && !result.some((vehicle) => vehicle.id === selectedVehicleId)) {
            setSelectedVehicleId("");
          }
        })
        .catch((reason: unknown) => {
          if (active) setError(reason instanceof Error ? reason.message : "Could not search vehicles.");
        });
    }, 180);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [props.shopId, props.token, vehicleSearch, selectedVehicleId]);

  async function archiveFitment(fitment: ProductFitment) {
    setError("");
    try {
      await api(
        `/products/${props.product.id}/fitments/${fitment.id}?shop_id=${encodeURIComponent(props.shopId)}`,
        props.token,
        { method: "PATCH", body: JSON.stringify({ is_active: false }) },
      );
      setRevision((value) => value + 1);
      await props.onChanged();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not remove this fitment.");
    }
  }

  return <div className="fitment-manager">
    <p className="muted">
      Link this part to reusable vehicle variants. The catalogue list shows a short label;
      the full engine and body specifications stay here.
    </p>
    {error && <p className="error-message" role="alert">{error}</p>}
    <section className="fitment-list" aria-label="Vehicle compatibility">
      <h3>Compatible vehicles</h3>
      {loading ? <p className="muted">Loading fitments…</p> : fitments.length === 0 ? (
        <EmptyState title="No compatible vehicles recorded" text="Add a vehicle variant below. No catalogue data has been preloaded." />
      ) : fitments.map((fitment) => (
        <article className="fitment-card" key={fitment.id}>
          <div className="fitment-card-heading">
            <strong>{fitment.vehicle.summary}</strong>
            <button className="text-button" type="button" onClick={() => void archiveFitment(fitment)}>
              Remove
            </button>
          </div>
          <div className="fitment-specs">
            {fitment.vehicle.model_code && <span>Model code: {fitment.vehicle.model_code}</span>}
            {fitment.vehicle.body_code && <span>Body: {fitment.vehicle.body_code}</span>}
            {fitment.vehicle.trim && <span>Trim: {fitment.vehicle.trim}</span>}
            {fitment.vehicle.engine_code && <span>Engine code: {fitment.vehicle.engine_code}</span>}
            {fitment.vehicle.engine_description && <span>Engine: {fitment.vehicle.engine_description}</span>}
            {fitment.vehicle.engine_displacement_cc && <span>Displacement: {numberFormat.format(Number(fitment.vehicle.engine_displacement_cc))} cc</span>}
            {fitment.vehicle.fuel_type && <span>Fuel: {fitment.vehicle.fuel_type}</span>}
            {fitment.vehicle.power_kw && <span>Power: {fitment.vehicle.power_kw} kW</span>}
            {(fitment.vehicle.production_start_year || fitment.vehicle.production_end_year) && (
              <span>
                Vehicle production: {fitment.vehicle.production_start_year ?? "—"}–{fitment.vehicle.production_end_year ?? "present"}
              </span>
            )}
            {(fitment.start_year || fitment.end_year) && (
              <span>Part fitment: {fitment.start_year ?? "—"}–{fitment.end_year ?? "present"}</span>
            )}
          </div>
          {fitment.source_application && <p className="fitment-source">{fitment.source_application}</p>}
          {fitment.source_name && <small className="muted">Source: {fitment.source_name}</small>}
          {fitment.notes && <small className="muted">{fitment.notes}</small>}
        </article>
      ))}
    </section>

    <section className="fitment-create">
      <h3>Add compatible vehicle</h3>
      <FormShell submitLabel="Save vehicle fitment" onSubmit={async (event) => {
        const data = new FormData(event.currentTarget);
        const optionalText = (name: string) => String(data.get(name) ?? "").trim() || null;
        const optionalNumber = (name: string) => {
          const value = String(data.get(name) ?? "").trim();
          return value ? Number(value) : null;
        };
        const vehicle = selectedVehicleId
          ? { vehicle_id: selectedVehicleId }
          : {
              vehicle: {
                make: data.get("make"),
                model: data.get("model"),
                generation: optionalText("generation"),
                model_code: optionalText("model_code"),
                body_code: optionalText("body_code"),
                trim: optionalText("trim"),
                engine_code: optionalText("engine_code"),
                engine_description: optionalText("engine_description"),
                engine_displacement_cc: optionalNumber("engine_displacement_cc"),
                fuel_type: optionalText("fuel_type"),
                power_kw: optionalNumber("power_kw"),
                production_start_year: optionalNumber("production_start_year"),
                production_end_year: optionalNumber("production_end_year"),
              },
            };
        await api(
          `/products/${props.product.id}/fitments?shop_id=${encodeURIComponent(props.shopId)}`,
          props.token,
          {
            method: "POST",
            body: JSON.stringify({
              ...vehicle,
              start_year: optionalNumber("fitment_start_year"),
              end_year: optionalNumber("fitment_end_year"),
              source_name: optionalText("source_name"),
              source_application: optionalText("source_application"),
              notes: optionalText("fitment_notes"),
            }),
          },
        );
        setSelectedVehicleId("");
        setVehicleSearch("");
        setRevision((value) => value + 1);
        await props.onChanged();
      }}>
        <label>Find an existing vehicle variant
          <input
            value={vehicleSearch}
            onChange={(event) => setVehicleSearch(event.target.value)}
            placeholder="Search make, model, engine or code"
          />
        </label>
        <label>Reuse existing variant <span className="optional-label">Or leave blank to create one</span>
          <select value={selectedVehicleId} onChange={(event) => setSelectedVehicleId(event.target.value)}>
            <option value="">Create a new vehicle variant</option>
            {vehicles.map((vehicle) => <option value={vehicle.id} key={vehicle.id}>{vehicle.summary}</option>)}
          </select>
        </label>
        {!selectedVehicleId && (
          <div className="vehicle-spec-form">
            <label>Make<input name="make" required maxLength={100} placeholder="Renault" /></label>
            <label>Model<input name="model" required maxLength={120} placeholder="Clio" /></label>
            <label>Generation<input name="generation" maxLength={100} placeholder="II" /></label>
            <label>Model code<input name="model_code" maxLength={100} /></label>
            <label>Body code<input name="body_code" maxLength={100} /></label>
            <label>Trim<input name="trim" maxLength={120} /></label>
            <label>Engine code<input name="engine_code" maxLength={120} /></label>
            <label>Engine description<input name="engine_description" maxLength={200} placeholder="1.2 16V" /></label>
            <label>Displacement (cc)<input name="engine_displacement_cc" type="number" min="0.1" step="0.1" /></label>
            <label>Fuel type<input name="fuel_type" maxLength={50} placeholder="Petrol / diesel / hybrid" /></label>
            <label>Power (kW)<input name="power_kw" type="number" min="0.01" step="0.01" /></label>
            <label>Production from<input name="production_start_year" type="number" min="1886" max="2200" /></label>
            <label>Production to<input name="production_end_year" type="number" min="1886" max="2200" /></label>
          </div>
        )}
        <div className="vehicle-spec-form">
          <label>Part fitment from<input name="fitment_start_year" type="number" min="1886" max="2200" /></label>
          <label>Part fitment to<input name="fitment_end_year" type="number" min="1886" max="2200" /></label>
          <label>Source catalogue<input name="source_name" maxLength={160} placeholder="Optional" /></label>
        </div>
        <label className="fitment-wide-field">Original application text<textarea name="source_application" rows={3} maxLength={1000} placeholder="Keep the source's full application wording and date notation." /></label>
        <label className="fitment-wide-field">Internal notes<textarea name="fitment_notes" rows={2} /></label>
      </FormShell>
    </section>
  </div>;
}

function MovementList(props: { movements: Movement[]; expanded?: boolean }) {
  if (props.movements.length === 0) return <EmptyState title="Nothing here yet" text="Posted receipts, issues and transfers will appear here." />;
  return <div className={`movement-list ${props.expanded ? "movement-expanded" : ""}`}>
    {props.movements.map((movement) => {
      const positive = ["initial_stock", "receipt"].includes(movement.transaction_type);
      return <div className="movement-row" key={movement.transaction_id}>
        <div className={`movement-icon ${positive ? "movement-positive" : "movement-neutral"}`}>{positive ? "↓" : "↗"}</div>
        <div className="movement-info">
          <strong>{movement.product_reference} <span>· {movement.product_designation}</span></strong>
          <small>{transactionLabels[movement.transaction_type] ?? movement.transaction_type} {movement.source_location_code && `· ${movement.source_location_code}`} {movement.destination_location_code && `→ ${movement.destination_location_code}`}</small>
        </div>
        <div className="movement-amount">
          <strong className={positive ? "positive-value" : ""}>{positive ? "+" : "−"}{numberFormat.format(Number(movement.quantity))}</strong>
          <small>{new Date(movement.transaction_date).toLocaleDateString()}</small>
        </div>
      </div>;
    })}
  </div>;
}

function EmptyState(props: { title: string; text: string }) {
  return <div className="empty-state"><div className="empty-icon">◌</div><strong>{props.title}</strong><p>{props.text}</p></div>;
}

function Modal(props: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  return <div className="modal-backdrop" onMouseDown={(event) => {
    if (event.target === event.currentTarget) props.onClose();
  }}>
    <section className={`modal ${props.wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby="modal-title">
      <div className="modal-heading"><h2 id="modal-title">{props.title}</h2><button className="icon-button" onClick={props.onClose} aria-label="Close dialog">×</button></div>
      {props.children}
    </section>
  </div>;
}

function FormShell(props: { onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>; children: ReactNode; submitLabel: string; disabled?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await props.onSubmit(event);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The operation could not be completed.");
    } finally {
      setBusy(false);
    }
  }
  return <form className="form-stack modal-form" onSubmit={submit}>
    {props.children}
    {error && <p className="error-message">{error}</p>}
    <button className="button button-primary" disabled={busy || props.disabled}>{busy ? "Saving..." : props.submitLabel}</button>
  </form>;
}

type ProductPricingScenario = "inherited" | "private" | "supplier" | "manual";

function roundPrice(value: number) {
  return Math.round((value + Number.EPSILON) * 1000) / 1000;
}

function defaultMargin(purchasePrice: string) {
  return purchasePrice !== "" && Number(purchasePrice) >= 100 ? 30 : 35;
}

function suggestedSupplierPrice(
  purchasePrice: string,
  marginPercent: number,
  vatRate: string,
) {
  const cost = Number(purchasePrice);
  const vat = Number(vatRate);
  if (
    !purchasePrice.trim() ||
    !vatRate.trim() ||
    !Number.isFinite(cost) ||
    !Number.isFinite(vat)
  ) return null;
  const saleHt = roundPrice(cost * (1 + marginPercent / 100));
  return {
    ht: saleHt,
    ttc: roundPrice(saleHt * (1 + vat / 100)),
  };
}

function salePriceIncludingTax(salePriceHt: string, vatRate: string) {
  const saleHt = Number(salePriceHt);
  const vat = Number(vatRate);
  if (
    !salePriceHt.trim() ||
    !vatRate.trim() ||
    !Number.isFinite(saleHt) ||
    !Number.isFinite(vat) ||
    vat < 0 ||
    vat > 100
  ) return null;
  return roundPrice(saleHt * (1 + vat / 100)).toFixed(3);
}

async function ensureBrandId(
  token: string,
  shopId: string,
  brands: Brand[],
  brandName: string,
  onBrandCreated: (brand: Brand) => void,
): Promise<string | null> {
  const normalized = brandName.trim();
  if (!normalized) return null;
  const existing = brands.find(
    (brand) => brand.name.toLocaleLowerCase() === normalized.toLocaleLowerCase(),
  );
  if (existing) return existing.id;
  const created = await api<Brand>(`/brands?shop_id=${encodeURIComponent(shopId)}`, token, {
    method: "POST",
    body: JSON.stringify({ name: normalized }),
  });
  onBrandCreated(created);
  return created.id;
}

function ProductForm(props: {
  token: string;
  shopId: string;
  units: Unit[];
  brands: Brand[];
  onBrandCreated: (brand: Brand) => void;
  onSaved: () => Promise<void>;
}) {
  const [scenario, setScenario] = useState<ProductPricingScenario>("supplier");
  const [purchasePrice, setPurchasePrice] = useState("");
  const [salePriceOverride, setSalePriceOverride] = useState("");
  const [marginText, setMarginText] = useState("35");
  const [customMargin, setCustomMargin] = useState(false);
  const [vatRate, setVatRate] = useState("19");
  const marginPercent = customMargin ? Number(marginText) : defaultMargin(purchasePrice);
  const suggested = suggestedSupplierPrice(purchasePrice, marginPercent, vatRate);
  const calculatedSalePriceHt = salePriceOverride.trim() || suggested?.ht.toFixed(3) || "";
  const displayedSalePriceHt = scenario === "supplier"
    ? calculatedSalePriceHt
    : salePriceOverride.trim();
  const displayedSalePriceTtc = salePriceIncludingTax(displayedSalePriceHt, vatRate);

  return <FormShell submitLabel="Create product" onSubmit={async (event) => {
    const data = new FormData(event.currentTarget);
    const purchase = purchasePrice.trim();
    const saleOverride = salePriceOverride.trim();
    if (scenario !== "inherited" && (!purchase || !Number.isFinite(Number(purchase)))) {
      throw new Error("Enter a valid purchase price for this purchase type.");
    }
    if (!vatRate.trim() || !Number.isFinite(Number(vatRate)) ||
        Number(vatRate) < 0 || Number(vatRate) > 100) {
      throw new Error("TVA rate must be between 0 and 100.");
    }
    if (scenario === "supplier" && (
      (customMargin && !marginText.trim()) ||
      !Number.isFinite(marginPercent) || marginPercent < 0 || marginPercent > 100
    )) {
      throw new Error("Margin must be between 0 and 100.");
    }
    const salePrice = scenario === "supplier"
      ? saleOverride || (suggested ? suggested.ht.toFixed(3) : "")
      : saleOverride;
    if (!salePrice) {
      throw new Error("Enter a sale price, or use the suggested price for a supplier invoice.");
    }
    const brandId = await ensureBrandId(
      props.token,
      props.shopId,
      props.brands,
      String(data.get("brand_name") ?? ""),
      props.onBrandCreated,
    );
    await api(`/products?shop_id=${props.shopId}`, props.token, {
      method: "POST",
      body: JSON.stringify({
        internal_reference: data.get("reference"),
        designation: data.get("designation"),
        description: data.get("description") || null,
        brand_id: brandId,
        unit_id: data.get("unit_id"),
        minimum_stock: data.get("minimum_stock") || null,
        purchase_price: scenario === "inherited" ? null : purchase,
        sale_price: salePrice,
        sale_price_ttc: salePriceIncludingTax(salePrice, vatRate),
        sale_tax_rate: vatRate,
      }),
    });
    await props.onSaved();
  }}>
    <label>Internal reference<input name="reference" required maxLength={120} /></label>
    <label>Product designation<input name="designation" required maxLength={300} /></label>
    <label>Brand / manufacturer
      <input name="brand_name" list="product-brand-options" maxLength={160} placeholder="Choose or enter a brand" />
      <datalist id="product-brand-options">{props.brands.map((brand) => <option value={brand.name} key={brand.id} />)}</datalist>
    </label>
    <label>Full product description<textarea name="description" rows={4} maxLength={5000} placeholder="Specifications, engine fitment, notes..." /></label>
    <label>Unit
      <select name="unit_id" required>{props.units.map((unit) => <option value={unit.id} key={unit.id}>{unit.name}</option>)}</select>
    </label>
    <label>Minimum stock <span className="optional-label">Optional</span><input name="minimum_stock" type="number" min="0" step="0.001" /></label>
    <label>Purchase scenario
      <select value={scenario} onChange={(event) => setScenario(event.target.value as ProductPricingScenario)}>
        <option value="inherited">Inherited stock — purchase cost unknown</option>
        <option value="private">Private / closing stock — no TVA</option>
        <option value="supplier">Supplier invoice — purchase price HT</option>
      </select>
    </label>
    {scenario !== "inherited" && (
      <label>{scenario === "supplier" ? "Purchase price HT" : "Purchase price (no TVA)"}
        <input type="number" min="0" step="0.001" value={purchasePrice} onChange={(event) => setPurchasePrice(event.target.value)} />
      </label>
    )}
    {scenario === "supplier" && (
      <>
        <label>Margin on purchase price (%)
          <input type="number" min="0" max="100" step="0.01" value={customMargin ? marginText : defaultMargin(purchasePrice)} onChange={(event) => {
            setMarginText(event.target.value);
            setCustomMargin(true);
          }} />
          <small>Defaults to 35% below 100 TND, otherwise 30%.</small>
        </label>
      </>
    )}
    <label>TVA rate for price calculation (%)
      <input type="number" min="0" max="100" step="0.01" value={vatRate} onChange={(event) => setVatRate(event.target.value)} />
    </label>
    {displayedSalePriceHt && (
      <div className="muted price-suggestion" role="status">
        <strong>Sale prices (TND)</strong>
        <span>{priceFormat.format(Number(displayedSalePriceHt))} HT</span>
        {displayedSalePriceTtc !== null && (
          <span>{priceFormat.format(Number(displayedSalePriceTtc))} TTC at {vatRate}% TVA</span>
        )}
        {scenario === "supplier" && purchasePrice && (
          <small>
            Purchase price: {priceFormat.format(Number(purchasePrice))} TND HT ·
            margin: {marginPercent}%.
          </small>
        )}
        <small>Invoices for companies use HT; non-assujetti invoices use TTC. Enter the purchase price HT and AMS calculates both sale prices.</small>
      </div>
    )}
    <label>{scenario === "supplier" ? "Optional sale price HT override" : "Sale price HT"}
      <input name="sale_price" type="number" min="0" step="0.001" required={scenario !== "supplier"} value={salePriceOverride} onChange={(event) => setSalePriceOverride(event.target.value)} placeholder={scenario === "supplier" && suggested ? suggested.ht.toFixed(3) : ""} />
      {scenario === "supplier" && <small>Leave blank to use the calculated HT price; you can override it.</small>}
    </label>
    <p className="muted">After saving, use “Place stock” to record the quantity and shelf/bin location.</p>
  </FormShell>;
}

function ProductPriceForm(props: {
  token: string;
  shopId: string;
  product: Product;
  brands: Brand[];
  onBrandCreated: (brand: Brand) => void;
  onSaved: () => Promise<void>;
}) {
  const [scenario, setScenario] = useState<ProductPricingScenario>("supplier");
  const [purchasePrice, setPurchasePrice] = useState(props.product.purchase_price ?? "");
  const [salePrice, setSalePrice] = useState("");
  const [marginText, setMarginText] = useState("35");
  const [customMargin, setCustomMargin] = useState(false);
  const [vatRate, setVatRate] = useState(props.product.sale_tax_rate ?? "19");
  const [pricingChanged, setPricingChanged] = useState(false);
  const [recalculateSaleHt, setRecalculateSaleHt] = useState(false);
  const marginPercent = customMargin ? Number(marginText) : defaultMargin(purchasePrice);
  const suggested = suggestedSupplierPrice(purchasePrice, marginPercent, vatRate);
  const supplierSalePrice = salePrice.trim() ||
    (recalculateSaleHt ? suggested?.ht.toFixed(3) : props.product.sale_price) ||
    suggested?.ht.toFixed(3) || "";
  const supplierSalePriceTtc = salePriceIncludingTax(supplierSalePrice, vatRate);

  return <FormShell submitLabel="Save prices" onSubmit={async (event) => {
    const data = new FormData(event.currentTarget);
    const updates: Record<string, string | null> = {
      description: String(data.get("description") ?? "").trim() || null,
    };
    if (scenario === "inherited") {
      updates.purchase_price = null;
    } else if (scenario === "private") {
      if (!purchasePrice || !Number.isFinite(Number(purchasePrice))) {
        throw new Error("Enter a valid purchase price for this no-TVA purchase.");
      }
      updates.purchase_price = purchasePrice;
    } else {
      updates.purchase_price = purchasePrice || null;
    }
    if (scenario === "manual" || scenario === "inherited") {
      if (!vatRate.trim() || !Number.isFinite(Number(vatRate)) ||
          Number(vatRate) < 0 || Number(vatRate) > 100) {
        throw new Error("TVA rate must be between 0 and 100.");
      }
      updates.sale_price = salePrice || null;
      updates.sale_price_ttc = salePriceIncludingTax(salePrice, vatRate);
      updates.sale_tax_rate = vatRate;
    } else if (scenario === "supplier") {
      if (!purchasePrice || (customMargin && !marginText.trim()) ||
          !Number.isFinite(marginPercent) || marginPercent < 0 ||
          marginPercent > 100 || !Number.isFinite(Number(vatRate)) ||
          Number(vatRate) < 0 || Number(vatRate) > 100) {
        throw new Error("Enter valid purchase, margin, and TVA values.");
      }
      updates.purchase_price = purchasePrice;
      if (pricingChanged) {
        updates.sale_price = supplierSalePrice || null;
        updates.sale_price_ttc = supplierSalePriceTtc;
        updates.sale_tax_rate = vatRate;
      }
    }
    const brandId = await ensureBrandId(
      props.token,
      props.shopId,
      props.brands,
      String(data.get("brand_name") ?? ""),
      props.onBrandCreated,
    );
    updates.brand_id = brandId;
    await api(
      `/products/${props.product.id}?shop_id=${encodeURIComponent(props.shopId)}`,
      props.token,
      {
        method: "PATCH",
        body: JSON.stringify({
          ...updates,
          description: String(data.get("description") ?? "").trim() || null,
        }),
      },
    );
    await props.onSaved();
  }}>
    <label>Brand / manufacturer
      <input name="brand_name" list={`brand-options-${props.product.id}`} defaultValue={props.product.brand_name ?? ""} maxLength={160} />
      <datalist id={`brand-options-${props.product.id}`}>{props.brands.map((brand) => <option value={brand.name} key={brand.id} />)}</datalist>
    </label>
    <label>Full product description<textarea name="description" rows={4} maxLength={5000} defaultValue={props.product.description ?? ""} /></label>
    <label>Price update type
      <select value={scenario} onChange={(event) => {
        const nextScenario = event.target.value as ProductPricingScenario;
        setScenario(nextScenario);
        setSalePrice(nextScenario === "supplier" ? "" : props.product.sale_price ?? "");
        setPricingChanged(nextScenario === "supplier");
        setRecalculateSaleHt(nextScenario === "supplier");
      }}>
        <option value="manual">Manual / inherited stock</option>
        <option value="private">Private / closing stock — update cost, keep sale price</option>
        <option value="supplier">Supplier invoice HT — calculate sale price</option>
      </select>
    </label>
    {scenario !== "inherited" && (
      <label>{scenario === "supplier" ? "Purchase price HT" : "Purchase price"}
        <input type="number" min="0" step="0.001" value={purchasePrice} onChange={(event) => {
          setPurchasePrice(event.target.value);
          if (scenario === "supplier") {
            setPricingChanged(true);
            setRecalculateSaleHt(true);
          }
        }} />
      </label>
    )}
    {scenario === "inherited" && <p className="muted">Purchase cost will be marked unknown. Sales can proceed without a remise, but profit cannot be verified.</p>}
    {scenario === "private" && <p className="muted">The current selling price is preserved for this no-TVA purchase.</p>}
    {scenario === "supplier" && (
      <>
        <label>Margin on purchase price (%)
          <input type="number" min="0" max="100" step="0.01" value={customMargin ? marginText : defaultMargin(purchasePrice)} onChange={(event) => {
            setMarginText(event.target.value);
            setCustomMargin(true);
            setPricingChanged(true);
            setRecalculateSaleHt(true);
          }} />
          <small>Defaults to 35% below 100 TND, otherwise 30%.</small>
        </label>
        <label>Optional sale price HT override
          <input type="number" min="0" step="0.001" value={salePrice} onChange={(event) => {
            setSalePrice(event.target.value);
            setPricingChanged(true);
            setRecalculateSaleHt(false);
          }} placeholder={suggested?.ht.toFixed(3) ?? ""} />
          <small>Leave blank to use the calculated HT price.</small>
        </label>
      </>
    )}
    {scenario !== "private" && scenario !== "supplier" && (
      <>
        <label>TVA rate for price calculation (%)
          <input type="number" min="0" max="100" step="0.01" value={vatRate} onChange={(event) => setVatRate(event.target.value)} />
        </label>
        <label>Sale price HT
          <input type="number" min="0" step="0.001" value={salePrice} onChange={(event) => setSalePrice(event.target.value)} />
        </label>
        {salePrice && (
          <div className="muted price-suggestion" role="status">
            <strong>Sale prices (TND)</strong>
            <span>{priceFormat.format(Number(salePrice))} HT</span>
            <span>{priceFormat.format(Number(salePriceIncludingTax(salePrice, vatRate)))} TTC at {vatRate}% TVA</span>
            <small>Invoices for companies use HT; non-assujetti invoices use TTC.</small>
          </div>
        )}
      </>
    )}
    {scenario === "supplier" && (
      <label>TVA rate for price calculation (%)
        <input type="number" min="0" max="100" step="0.01" value={vatRate} onChange={(event) => {
          setVatRate(event.target.value);
          setPricingChanged(true);
        }} />
      </label>
    )}
    {scenario === "supplier" && suggested && (
      <div className="muted price-suggestion" role="status" aria-live="polite">
        <strong>Calculated sale prices</strong>
        <span>Purchase: {priceFormat.format(Number(purchasePrice))} TND HT</span>
        <span>Sale: {priceFormat.format(Number(supplierSalePrice))} TND HT</span>
        {supplierSalePriceTtc !== null && (
          <span>Customer price: {priceFormat.format(Number(supplierSalePriceTtc))} TND TTC</span>
        )}
        <small>{marginPercent}% margin · {vatRate}% TVA. Changing purchase HT recalculates both sale prices immediately.</small>
      </div>
    )}
    {scenario === "private" && (
      <>
        <p className="muted">The current HT and TTC sale prices are preserved for this no-TVA purchase.</p>
        <div className="muted price-suggestion">
          <strong>Current sale prices (TND)</strong>
          <span>{props.product.sale_price === null ? "HT price not set" : `${priceFormat.format(Number(props.product.sale_price))} HT`}</span>
          <span>{props.product.sale_price_ttc === null ? "TTC price not set" : `${priceFormat.format(Number(props.product.sale_price_ttc))} TTC`}</span>
        </div>
      </>
    )}
    <p className="muted">Use “Place stock” to set the product’s shelf/bin quantities.</p>
  </FormShell>;
}

function LocationForm(props: { token: string; shopId: string; onSaved: () => Promise<void> }) {
  return <FormShell submitLabel="Create location" onSubmit={async (event) => {
    const data = new FormData(event.currentTarget);
    await api("/locations", props.token, {
      method: "POST",
      body: JSON.stringify({
        shop_id: props.shopId,
        location_code: data.get("code"),
        name: data.get("name"),
        location_type: data.get("type"),
      }),
    });
    await props.onSaved();
  }}>
    <label>Location code<input name="code" required maxLength={80} placeholder="e.g. A1-S2" /></label>
    <label>Name<input name="name" required maxLength={200} placeholder="e.g. Shelf 2" /></label>
    <label>Location type<select name="type"><option value="area">Storage area</option><option value="shelf">Shelf</option><option value="bin">Box / bin</option><option value="other">Other</option></select></label>
  </FormShell>;
}

function AccountForm(props: { token: string; shopId: string; onSaved: () => void }) {
  return <FormShell submitLabel="Create staff account" onSubmit={async (event) => {
    const form = event.currentTarget;
    const data = new FormData(form);
    await api("/users", props.token, {
      method: "POST",
      body: JSON.stringify({
        username: data.get("username"),
        full_name: data.get("full_name"),
        password: data.get("password"),
        shop_id: props.shopId,
      }),
    });
    props.onSaved();
    form.reset();
  }}>
    <label>Full name<input name="full_name" required maxLength={200} autoComplete="name" /></label>
    <label>Username<input name="username" required maxLength={120} autoComplete="username" /></label>
    <label>Temporary password<input name="password" type="password" required minLength={11} autoComplete="new-password" /></label>
    <p className="muted">Share the temporary password securely and ask the user to change it.</p>
  </FormShell>;
}

function MovementForm(props: {
  token: string;
  shopId: string;
  products: Product[];
  locations: Location[];
  initialProductId?: string;
  onSaved: () => Promise<void>;
}) {
  const [kind, setKind] = useState("receipt");
  const needsSource = kind === "issue" || kind === "transfer" || kind === "adjustment_out";
  const needsDestination = kind === "receipt" || kind === "initial_stock" || kind === "transfer" || kind === "adjustment_in";
  return <FormShell submitLabel="Post transaction" onSubmit={async (event) => {
    const data = new FormData(event.currentTarget);
    const transactionType = kind.startsWith("adjustment") ? "adjustment" : kind;
    await api("/inventory/transactions", props.token, {
      method: "POST",
      body: JSON.stringify({
        shop_id: props.shopId,
        transaction_type: transactionType,
        product_id: data.get("product_id"),
        quantity: data.get("quantity"),
        source_location_id: needsSource ? data.get("source_location_id") : null,
        destination_location_id: needsDestination ? data.get("destination_location_id") : null,
        reason: data.get("reason") || null,
        reference_number: data.get("reference_number") || null,
      }),
    });
    await props.onSaved();
  }} disabled={props.products.length === 0 || props.locations.length === 0}>
    {props.products.length === 0 && <p className="muted">Create a product before recording stock.</p>}
    {props.locations.length === 0 && <p className="muted">Create a storage location before recording stock.</p>}
    <label>Operation
      <select value={kind} onChange={(event) => setKind(event.target.value)}>
        <option value="receipt">Receive stock</option>
        <option value="initial_stock">Opening stock</option>
        <option value="issue">Remove stock</option>
        <option value="transfer">Transfer between locations</option>
        <option value="adjustment_in">Positive adjustment</option>
        <option value="adjustment_out">Negative adjustment</option>
      </select>
    </label>
    <label>Product<select name="product_id" required defaultValue={props.initialProductId}>{props.products.map((product) => <option value={product.id} key={product.id}>{product.internal_reference} — {product.designation}</option>)}</select></label>
    <label>Quantity<input name="quantity" type="number" required min="0.001" step="0.001" /></label>
    {needsSource && <label>From location<select name="source_location_id" required>{props.locations.map((location) => <option key={location.id} value={location.id}>{location.location_code} — {location.name}</option>)}</select></label>}
    {needsDestination && <label>To location<select name="destination_location_id" required>{props.locations.map((location) => <option key={location.id} value={location.id}>{location.location_code} — {location.name}</option>)}</select></label>}
    {kind.startsWith("adjustment") && <label>Reason<input name="reason" required maxLength={1000} /></label>}
    <label>Reference <span className="optional-label">Optional</span><input name="reference_number" maxLength={120} /></label>
  </FormShell>;
}

export default App;
