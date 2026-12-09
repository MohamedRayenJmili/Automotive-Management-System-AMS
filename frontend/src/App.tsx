import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import {
  api,
  Balance,
  Location,
  Login,
  Movement,
  Product,
  Unit,
  User,
} from "./api";

type View = "overview" | "products" | "stock" | "activity" | "accounts";

const numberFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 });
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
  const [showLocation, setShowLocation] = useState(false);
  const [showMovement, setShowMovement] = useState(false);

  const loadData = useCallback(async () => {
    if (!token || !shopId) return;
    setError("");
    try {
      const query = `?shop_id=${encodeURIComponent(shopId)}`;
      const [productResponse, locationResponse, balanceResponse, movementResponse, unitResponse] =
        await Promise.all([
          api<{ items: Product[]; total: number }>(
            `/products${query}&limit=200`,
            token,
          ),
          api<Location[]>(`/locations${query}`, token),
          api<Balance[]>(`/inventory/balances${query}`, token),
          api<Movement[]>(`/inventory/movements${query}&limit=100`, token),
          api<Unit[]>("/units", token),
        ]);
      setProducts(productResponse.items);
      setLocations(locationResponse);
      setBalances(balanceResponse);
      setMovements(movementResponse);
      setUnits(unitResponse);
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
          <div className="breadcrumb">Workspace <span>/</span> Inventory</div>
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
              <p className="muted">A clear view of your products, stock and movements.</p>
            </div>
            <div className="heading-actions">
              <button className="button button-outline" onClick={() => setShowLocation(true)}>
                <span>＋</span> Add location
              </button>
              <button className="button button-primary" onClick={() => setShowMovement(true)}>
                <span>⇄</span> Stock movement
              </button>
            </div>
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
                <ProductTable products={visibleProducts.slice(0, 6)} onSelect={() => setView("products")} />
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
                subtitle={`${products.length} active catalogue items`}
                action={<button className="button button-primary button-small" onClick={() => setShowProduct(true)}>＋ New product</button>}
              />
              <SearchBox value={search} onChange={setSearch} />
              <ProductTable products={visibleProducts} />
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
          onSaved={async () => {
            setShowProduct(false);
            setNotice("Product added to the catalogue.");
            await loadData();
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
      {showMovement && <Modal title="Record stock movement" onClose={() => setShowMovement(false)}>
        <MovementForm
          token={token}
          shopId={shopId}
          products={products}
          locations={locations}
          onSaved={async () => {
            setShowMovement(false);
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

function ProductTable(props: { products: Product[]; onSelect?: () => void }) {
  if (props.products.length === 0) return <EmptyState title="No products found" text="Try another search or add your first product." />;
  return <div className="table-scroll">
    <table>
      <thead><tr><th>Product</th><th>Brand</th><th className="align-right">Available</th><th>Status</th></tr></thead>
      <tbody>{props.products.map((product) => {
        const low = product.minimum_stock !== null && Number(product.stock_quantity) <= Number(product.minimum_stock);
        return <tr key={product.id} onClick={props.onSelect} className={props.onSelect ? "clickable-row" : ""}>
          <td><strong>{product.internal_reference}</strong><span className="cell-subtitle">{product.designation}</span></td>
          <td>{product.brand_name ?? <span className="muted">—</span>}</td>
          <td className="align-right quantity">{numberFormat.format(Number(product.stock_quantity))} <span className="unit-label">{product.unit_code}</span></td>
          <td><span className={`status-pill ${low ? "status-low" : "status-active"}`}><span />{low ? "Low stock" : "In stock"}</span></td>
        </tr>;
      })}</tbody>
    </table>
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

function Modal(props: { title: string; onClose: () => void; children: ReactNode }) {
  return <div className="modal-backdrop" onMouseDown={(event) => {
    if (event.target === event.currentTarget) props.onClose();
  }}>
    <section className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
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

function ProductForm(props: { token: string; shopId: string; units: Unit[]; onSaved: () => Promise<void> }) {
  return <FormShell submitLabel="Create product" onSubmit={async (event) => {
    const data = new FormData(event.currentTarget);
    await api(`/products?shop_id=${props.shopId}`, props.token, {
      method: "POST",
      body: JSON.stringify({
        internal_reference: data.get("reference"),
        designation: data.get("designation"),
        unit_id: data.get("unit_id"),
        minimum_stock: data.get("minimum_stock") || null,
      }),
    });
    await props.onSaved();
  }}>
    <label>Internal reference<input name="reference" required maxLength={120} /></label>
    <label>Product designation<input name="designation" required maxLength={300} /></label>
    <label>Unit
      <select name="unit_id" required>{props.units.map((unit) => <option value={unit.id} key={unit.id}>{unit.name}</option>)}</select>
    </label>
    <label>Minimum stock <span className="optional-label">Optional</span><input name="minimum_stock" type="number" min="0" step="0.001" /></label>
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

function MovementForm(props: { token: string; shopId: string; products: Product[]; locations: Location[]; onSaved: () => Promise<void> }) {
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
    <label>Product<select name="product_id" required>{props.products.map((product) => <option value={product.id} key={product.id}>{product.internal_reference} — {product.designation}</option>)}</select></label>
    <label>Quantity<input name="quantity" type="number" required min="0.001" step="0.001" /></label>
    {needsSource && <label>From location<select name="source_location_id" required>{props.locations.map((location) => <option key={location.id} value={location.id}>{location.location_code} — {location.name}</option>)}</select></label>}
    {needsDestination && <label>To location<select name="destination_location_id" required>{props.locations.map((location) => <option key={location.id} value={location.id}>{location.location_code} — {location.name}</option>)}</select></label>}
    {kind.startsWith("adjustment") && <label>Reason<input name="reason" required maxLength={1000} /></label>}
    <label>Reference <span className="optional-label">Optional</span><input name="reference_number" maxLength={120} /></label>
  </FormShell>;
}

export default App;
