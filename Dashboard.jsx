import { useState, useMemo } from "react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, BarChart, Bar, XAxis, YAxis } from "recharts";
import { Upload, TrendingUp, AlertTriangle, Repeat, Ban } from "lucide-react";

// ---- Design tokens ----
// Ledger-inspired palette: deep ink navy for structure, a single warm
// signal color (amber) reserved for money-moving alerts (price hikes,
// savings opportunities) so it reads as "attention", not decoration.
const INK = "#1B2430";
const PAPER = "#F7F5F0";
const LINE = "#D9D4C7";
const SIGNAL = "#C97A2B";
const GOOD = "#3F6650";
const CATEGORY_COLORS = ["#3F6650", "#C97A2B", "#5B6EE1", "#8C5383", "#2E7D8C", "#A94438"];

const STATUS_META = {
  active: { label: "Active", color: GOOD },
  price_changed: { label: "Price changed", color: SIGNAL },
  dormant: { label: "Likely cancelled", color: "#8A8578" },
};

function Money({ value }) {
  return <span>${value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>;
}

function SubscriptionRow({ sub }) {
  const meta = STATUS_META[sub.status] || STATUS_META.active;
  return (
    <div style={{
      display: "grid",
      gridTemplateColumns: "1fr auto auto auto",
      gap: "16px",
      alignItems: "center",
      padding: "14px 4px",
      borderBottom: `1px solid ${LINE}`,
      fontFamily: "'Source Serif 4', Georgia, serif",
    }}>
      <div>
        <div style={{ fontSize: 15, color: INK, fontWeight: 600 }}>{sub.merchant}</div>
        <div style={{ fontSize: 12, color: "#8A8578", fontFamily: "'IBM Plex Mono', monospace", marginTop: 2 }}>
          {sub.cadence} · next {sub.next_expected_date || "—"}
        </div>
      </div>
      <div style={{ fontFamily: "'IBM Plex Mono', monospace", fontSize: 13, color: "#8A8578" }}>
        {Math.round(sub.confidence * 100)}% conf.
      </div>
      <div style={{
        fontSize: 11, fontFamily: "'IBM Plex Mono', monospace", textTransform: "uppercase",
        letterSpacing: "0.05em", color: meta.color, border: `1px solid ${meta.color}`,
        borderRadius: 3, padding: "2px 8px",
      }}>
        {meta.label}
      </div>
      <div style={{ fontSize: 16, color: INK, fontWeight: 600, fontFamily: "'IBM Plex Mono', monospace", minWidth: 70, textAlign: "right" }}>
        <Money value={sub.avg_amount} />
      </div>
    </div>
  );
}

const SAMPLE_SUBSCRIPTIONS = [
  { merchant: "Netflix", category: "Streaming & Media", cadence: "monthly", avg_amount: 15.49, confidence: 0.99, status: "active", next_expected_date: "2026-08-15" },
  { merchant: "Spotify", category: "Music", cadence: "monthly", avg_amount: 12.99, confidence: 0.96, status: "price_changed", next_expected_date: "2026-08-03" },
  { merchant: "Adobe Creative Cloud", category: "Software & SaaS", cadence: "monthly", avg_amount: 54.99, confidence: 0.98, status: "active", next_expected_date: "2026-08-11" },
  { merchant: "Hulu", category: "Streaming & Media", cadence: "monthly", avg_amount: 17.99, confidence: 0.94, status: "active", next_expected_date: "2026-08-06" },
  { merchant: "Planet Fitness", category: "Fitness & Wellness", cadence: "monthly", avg_amount: 24.99, confidence: 0.97, status: "dormant", next_expected_date: null },
  { merchant: "NYTimes", category: "News & Publications", cadence: "annual", avg_amount: 195.00, confidence: 0.88, status: "active", next_expected_date: "2027-02-01" },
];

export default function Dashboard() {
  const [subscriptions] = useState(SAMPLE_SUBSCRIPTIONS);
  const [filter, setFilter] = useState("all");

  const annualCost = useMemo(() => {
    const perYear = { weekly: 52, biweekly: 26, monthly: 12, quarterly: 4, semiannual: 2, annual: 1 };
    return subscriptions
      .filter(s => s.status !== "dormant")
      .reduce((sum, s) => sum + s.avg_amount * (perYear[s.cadence] || 12), 0);
  }, [subscriptions]);

  const categoryTotals = useMemo(() => {
    const totals = {};
    subscriptions.filter(s => s.status !== "dormant").forEach(s => {
      totals[s.category] = (totals[s.category] || 0) + s.avg_amount;
    });
    return Object.entries(totals).map(([name, value]) => ({ name, value }));
  }, [subscriptions]);

  const duplicates = useMemo(() => {
    const byCategory = {};
    subscriptions.filter(s => s.status === "active").forEach(s => {
      (byCategory[s.category] ||= []).push(s);
    });
    return Object.entries(byCategory).filter(([, list]) => list.length > 1);
  }, [subscriptions]);

  const visible = filter === "all" ? subscriptions : subscriptions.filter(s => s.status === filter);

  return (
    <div style={{
      background: PAPER, minHeight: "100vh", padding: "40px 24px",
      fontFamily: "'IBM Plex Mono', monospace", color: INK,
    }}>
      <div style={{ maxWidth: 920, margin: "0 auto" }}>

        {/* Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", marginBottom: 32, borderBottom: `2px solid ${INK}`, paddingBottom: 16 }}>
          <div>
            <div style={{ fontSize: 11, letterSpacing: "0.12em", color: "#8A8578", textTransform: "uppercase" }}>Ledger</div>
            <h1 style={{ fontFamily: "'Source Serif 4', Georgia, serif", fontSize: 32, margin: "4px 0 0", fontWeight: 600 }}>
              Subscriptions & Spending
            </h1>
          </div>
          <button style={{
            display: "flex", alignItems: "center", gap: 8, background: INK, color: PAPER,
            border: "none", borderRadius: 4, padding: "10px 16px", fontSize: 13,
            fontFamily: "'IBM Plex Mono', monospace", cursor: "pointer",
          }}>
            <Upload size={14} /> Upload transactions
          </button>
        </div>

        {/* Top stats */}
        <div style={{ display: "grid", gridTemplateColumns: "1.2fr 1fr", gap: 24, marginBottom: 32 }}>
          <div style={{ background: INK, color: PAPER, borderRadius: 6, padding: 24 }}>
            <div style={{ fontSize: 11, textTransform: "uppercase", letterSpacing: "0.1em", opacity: 0.7 }}>
              Estimated annual subscription spend
            </div>
            <div style={{ fontFamily: "'Source Serif 4', Georgia, serif", fontSize: 42, marginTop: 8 }}>
              <Money value={annualCost} />
            </div>
            <div style={{ fontSize: 12, opacity: 0.6, marginTop: 6 }}>
              across {subscriptions.filter(s => s.status !== "dormant").length} active subscriptions
            </div>
          </div>

          <div style={{ background: "#fff", border: `1px solid ${LINE}`, borderRadius: 6, padding: 16 }}>
            <ResponsiveContainer width="100%" height={140}>
              <PieChart>
                <Pie data={categoryTotals} dataKey="value" nameKey="name" innerRadius={35} outerRadius={60} paddingAngle={2}>
                  {categoryTotals.map((_, i) => <Cell key={i} fill={CATEGORY_COLORS[i % CATEGORY_COLORS.length]} />)}
                </Pie>
                <Tooltip formatter={(v) => `$${v.toFixed(2)}/mo`} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Savings opportunity callout */}
        {duplicates.length > 0 && (
          <div style={{
            display: "flex", gap: 12, alignItems: "flex-start", background: "#FBF0E2",
            border: `1px solid ${SIGNAL}`, borderRadius: 6, padding: "14px 16px", marginBottom: 32,
          }}>
            <AlertTriangle size={18} color={SIGNAL} style={{ flexShrink: 0, marginTop: 2 }} />
            <div style={{ fontSize: 13 }}>
              <strong>Overlapping services detected.</strong> You're paying for {duplicates[0][1].length} {duplicates[0][0]} subscriptions
              ({duplicates[0][1].map(s => s.merchant).join(", ")}) — consider consolidating to save roughly{" "}
              <Money value={duplicates[0][1].slice(1).reduce((s, x) => s + x.avg_amount * 12, 0)} />/year.
            </div>
          </div>
        )}

        {/* Filter tabs */}
        <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
          {["all", "active", "price_changed", "dormant"].map(f => (
            <button key={f} onClick={() => setFilter(f)} style={{
              fontSize: 12, fontFamily: "'IBM Plex Mono', monospace", textTransform: "uppercase",
              letterSpacing: "0.05em", padding: "6px 12px", borderRadius: 4, cursor: "pointer",
              border: `1px solid ${filter === f ? INK : LINE}`,
              background: filter === f ? INK : "transparent",
              color: filter === f ? PAPER : "#8A8578",
            }}>
              {f.replace("_", " ")}
            </button>
          ))}
        </div>

        {/* Subscription list */}
        <div style={{ background: "#fff", border: `1px solid ${LINE}`, borderRadius: 6, padding: "4px 16px" }}>
          {visible.map((sub, i) => <SubscriptionRow key={i} sub={sub} />)}
        </div>

      </div>
    </div>
  );
}
