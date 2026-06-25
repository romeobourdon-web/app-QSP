import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  Bell,
  BookOpen,
  Calculator,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CirclePlus,
  Database,
  Droplets,
  Factory,
  Gauge,
  PackageCheck,
  Play,
  RefreshCw,
  Save,
  Settings,
  SlidersHorizontal,
  Tags,
  Upload,
  XCircle,
  Zap,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  Customized,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "./api";

const STATUS = {
  ok: { label: "Sous contrôle", className: "ok", Icon: CheckCircle2 },
  warning: { label: "À surveiller", className: "warning", Icon: AlertTriangle },
  violation: { label: "Violation", className: "violation", Icon: XCircle },
};

const STATION_ICONS = {
  droplets: Droplets,
  gauge: Gauge,
  tag: Tags,
};

const DRIFT_TYPES = [
  ["mean_drift", "Dérive moyenne"],
  ["viscosity_pressure_drift", "Viscosité / pression"],
  ["wear", "Usure lente"],
  ["step", "Saut brusque"],
  ["dispersion", "Dispersion"],
  ["outlier", "Point aberrant"],
  ["attribute_spike", "Pic défauts attributs"],
];

const PROJECT_AUTHORS = "Roméo B · Valentin D · Dimitri S · Ines L";

function flattenParameters(config) {
  return (config?.workstations || []).flatMap((station) =>
    station.parameters.map((parameter) => ({ ...parameter, station_name: station.name })),
  );
}

function findParameter(config, parameterId) {
  return flattenParameters(config).find((parameter) => parameter.id === parameterId);
}

function findSpec(parameter, formatId) {
  return parameter?.specs?.find((spec) => spec.format_id === formatId);
}

function statusInfo(status) {
  return STATUS[status] || STATUS.ok;
}

function displayValue(value, unit = "") {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const number = Math.abs(Number(value)) >= 10 ? Number(value).toFixed(2) : Number(value).toFixed(3);
  return `${number}${unit ? ` ${unit}` : ""}`;
}

function displayInteger(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toLocaleString("fr-FR");
}

function displayMetric(value, digits = 3) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toLocaleString("fr-FR", { maximumFractionDigits: digits });
}

function formatDateTime(value) {
  if (!value) return "—";
  return new Date(value).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatTime(value) {
  if (!value) return "—";
  return new Date(value).toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function capabilityLabel(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "Non calculé";
  if (Number(value) >= 1.67) return "Très capable";
  if (Number(value) >= 1.33) return "Capable";
  if (Number(value) >= 1) return "Juste capable";
  return "Non capable";
}

function capabilityClass(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "neutral";
  if (Number(value) >= 1.33) return "ok";
  if (Number(value) >= 1) return "warning";
  return "violation";
}

function frequencyToMinutes(value) {
  if (!value) return "";
  const match = String(value).match(/\d+/);
  return match ? match[0] : "";
}

function slugify(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

function parseDraftValue(value, type) {
  if (value === "" || value === null || value === undefined) return null;
  if (type === "integer") return Number.parseInt(value, 10);
  if (type === "number") return Number.parseFloat(value);
  return value;
}

function StatusBadge({ status }) {
  const info = statusInfo(status);
  const Icon = info.Icon;
  return (
    <span className={`status-badge ${info.className}`}>
      <Icon size={16} />
      {info.label}
    </span>
  );
}

function ChangeoverPanel({ config, status, refresh }) {
  const activeFormatId = status?.active_format_id || config?.settings?.active_format_id || "";
  const [nextFormatId, setNextFormatId] = useState(activeFormatId);
  const lineRunning = status?.line_state?.running ?? true;

  useEffect(() => {
    setNextFormatId(activeFormatId);
  }, [activeFormatId]);

  async function changeFormat() {
    await api.setActiveFormat(nextFormatId);
    await refresh();
  }

  async function stopLine() {
    await api.stopLine();
    await refresh();
  }

  async function startLine() {
    await api.startLine();
    await refresh();
  }

  return (
    <section className={`changeover-panel ${lineRunning ? "running" : "stopped"}`}>
      <div>
        <span className="eyebrow">Changement de série</span>
        <h2>Un seul format est autorisé sur la ligne</h2>
        <p>Changer de format arrête la ligne et démarre une nouvelle session de production vide.</p>
      </div>
      <div className="changeover-controls">
        <label>
          Prochain format
          <select value={nextFormatId} onChange={(event) => setNextFormatId(event.target.value)}>
            {(config?.formats || []).map((format) => (
              <option key={format.id} value={format.id}>
                {format.label}
              </option>
            ))}
          </select>
        </label>
        <button onClick={stopLine}>
          <XCircle size={17} />
          Arrêter
        </button>
        <button className="primary" onClick={startLine}>
          <Play size={17} />
          Démarrer
        </button>
        <button disabled={nextFormatId === activeFormatId} onClick={changeFormat}>
          <RefreshCw size={17} />
          Changer format
        </button>
      </div>
    </section>
  );
}

function Header({ config, status, role, setRole, route, setRoute, refresh }) {
  const activeFormatId = status?.active_format_id || config?.settings?.active_format_id || "";
  const dataMode = status?.data_mode || config?.settings?.data_mode || "simulation";
  const activeFormat = config?.formats?.find((format) => format.id === activeFormatId);
  const lineRunning = status?.line_state?.running ?? true;

  async function changeMode(mode) {
    await api.setDataMode(mode);
    await refresh();
  }

  return (
    <header className="app-header">
      <button className="brand" onClick={() => setRoute({ type: "home" })}>
        <Factory size={25} />
        <span>
          <strong>MSP/SPC</strong>
          <small>Projet QSP · {PROJECT_AUTHORS}</small>
        </span>
      </button>

      <div className="header-controls">
        <div className="active-format-chip">
          <span>Format actif ligne</span>
          <strong>{activeFormat?.label || activeFormatId}</strong>
          <small>{lineRunning ? "Ligne en marche" : "Ligne arrêtée / changement série"}</small>
        </div>

        <div className="segmented" aria-label="Rôle">
          <button className={role === "operator" ? "active" : ""} onClick={() => setRole("operator")}>
            Opérateur
          </button>
          <button className={role === "quality" ? "active" : ""} onClick={() => setRole("quality")}>
            Qualité
          </button>
        </div>

        {role === "quality" && (
          <div className="segmented compact" aria-label="Mode données">
            <button className={dataMode === "simulation" ? "active" : ""} onClick={() => changeMode("simulation")}>
              Simulation
            </button>
            <button className={dataMode === "import" ? "active" : ""} onClick={() => changeMode("import")}>
              Import
            </button>
          </div>
        )}

        <button className="icon-button" onClick={refresh} title="Rafraîchir">
          <RefreshCw size={18} />
        </button>

        <nav className="top-nav">
          <button className={route.type === "norms" ? "active" : ""} onClick={() => setRoute({ type: "norms" })}>
            <BookOpen size={17} />
            Normes
          </button>
          <button className={route.type === "alarms" ? "active" : ""} onClick={() => setRoute({ type: "alarms" })}>
            <Bell size={17} />
            Alarmes
          </button>
        </nav>

        {role === "quality" && (
          <nav className="top-nav">
            <button className={route.type === "config" ? "active" : ""} onClick={() => setRoute({ type: "config" })}>
              <Settings size={17} />
              Config
            </button>
            <button className={route.type === "import" ? "active" : ""} onClick={() => setRoute({ type: "import" })}>
              <Upload size={17} />
              CSV
            </button>
          </nav>
        )}
      </div>
    </header>
  );
}

function HomeLine({ status, config, setRoute, role, refresh }) {
  const stations = status?.workstations?.length ? status.workstations : config?.workstations || [];
  const lineState = status?.line_state || {};
  const activeFormat = config?.formats?.find((format) => format.id === status?.active_format_id);
  const lineRunning = lineState.running ?? true;
  const cycleSeconds = Number(lineState.cycle_seconds || 2);

  return (
    <main className="home-view">
      <section className="operator-hero">
        <div>
          <span className="eyebrow">Mode atelier</span>
          <h1>{lineRunning ? "Simulation ligne active" : "Ligne arrêtée"}</h1>
          <p>
            Format unique sur ligne : {activeFormat?.label || status?.active_format_id} · cycle {lineState.cycle_seconds || 2}s · suivi MSP en temps réel
          </p>
          <span className="project-authors">Projet QSP — {PROJECT_AUTHORS}</span>
        </div>
        {lineRunning ? <StatusBadge status={status?.global_status || "ok"} /> : <span className="status-badge stopped">Arrêt changement série</span>}
      </section>

      <section className="line-kpi-row">
        <div className={`kpi-cell primary-kpi ${lineRunning ? "live-kpi" : ""}`}>
          <span>Flacons sur la ligne</span>
          <strong>{displayInteger(lineState.bottles_on_line)}</strong>
          <small>capacité simulée {displayInteger(lineState.line_capacity)}</small>
        </div>
        <div className="kpi-cell">
          <span>Flacons terminés</span>
          <strong>{displayInteger(lineState.completed_bottles)}</strong>
          <small>acceptés {displayInteger(lineState.accepted_bottles)}</small>
        </div>
        <div className="kpi-cell">
          <span>Défauts détectés</span>
          <strong>{displayInteger(lineState.nonconforming_detected)}</strong>
          <small>quarantaine simulation</small>
        </div>
        <div className="kpi-cell">
          <span>Cadence nominale</span>
          <strong>{displayInteger(lineState.nominal_rate_bph)}</strong>
          <small>flacons / heure</small>
        </div>
      </section>

      {role === "quality" && <ChangeoverPanel config={config} status={status} refresh={refresh} />}

      <section className="line-board">
        <div className="line-meta">
          <div>
            <span className="eyebrow">Vue cellule</span>
            <h2>Position des flacons et état des postes</h2>
          </div>
          <span className="simulation-pill">
            <Play size={15} />
            {lineState.mode_label || "Simulation"} · {lineRunning ? "flux actif" : "flux arrêté"}
          </span>
        </div>

        <div className={`line-map ${lineRunning ? "running" : "stopped"}`} style={{ "--line-cycle": `${cycleSeconds}s` }}>
          <div className="conveyor-belt" aria-label="Convoyeur simulé">
            {(lineState.bottles || []).map((bottle, index) => (
              <span
                className={`sim-bottle ${statusInfo(bottle.status).className}`}
                key={bottle.id}
                style={{ left: `${bottle.progress}%`, "--flow-delay": `${(index % 9) * -0.16}s` }}
                title={`Flacon ${bottle.id}`}
              >
                <small>{bottle.id}</small>
              </span>
            ))}
          </div>

          <div className="station-row">
            {stations.map((station, index) => {
              const Icon = STATION_ICONS[station.icon] || Factory;
              const stationCount = lineState.counts_by_station?.[station.id] || 0;
              return (
                <button
                  className={`station-node ${statusInfo(station.status).className}`}
                  key={station.id}
                  onClick={() => setRoute({ type: "station", stationId: station.id })}
                >
                  <span className="station-machine">
                    <Icon size={34} />
                  </span>
                  <span className="station-index">{String.fromCharCode(65 + index)}</span>
                  <strong>{station.name}</strong>
                  <span className="station-count">
                    {displayInteger(stationCount)}
                    <small>flacons zone</small>
                  </span>
                  <StatusBadge status={station.status || "ok"} />
                </button>
              );
            })}
          </div>
        </div>
      </section>

      <section className="parameter-strip">
        {stations.flatMap((station) =>
          (station.parameters || []).map((parameter) => (
            <button
              key={parameter.id}
              className={`mini-tile ${statusInfo(parameter.status).className}`}
              onClick={() => setRoute({ type: "chart", parameterId: parameter.id, stationId: station.id })}
            >
              <span>{station.name}</span>
              <strong>{parameter.name}</strong>
              <small>{displayValue(parameter.latest_value, parameter.unit)}</small>
              {parameter.issues?.[0] && <em>{parameter.issues[0].label}</em>}
            </button>
          )),
        )}
      </section>
    </main>
  );
}

function StationDetail({ station, setRoute }) {
  if (!station) return null;
  return (
    <main className="detail-view">
      <button className="back-button" onClick={() => setRoute({ type: "home" })}>
        <ArrowLeft size={17} />
        Ligne
      </button>
      <section className="detail-heading">
        <div>
          <span className="eyebrow">Poste</span>
          <h1>{station.name}</h1>
          <p>{station.description}</p>
        </div>
        <StatusBadge status={station.status || "ok"} />
      </section>

      <section className="parameter-grid">
        {(station.parameters || []).map((parameter) => (
          <button
            className={`parameter-card ${statusInfo(parameter.status).className}`}
            key={parameter.id}
            onClick={() => setRoute({ type: "chart", parameterId: parameter.id, stationId: station.id })}
          >
            <span className="card-topline">
              <BarChart3 size={18} />
              {parameter.chart_type}
            </span>
            <strong>{parameter.name}</strong>
            <span className="recent-value">{displayValue(parameter.latest_value, parameter.unit)}</span>
            <StatusBadge status={parameter.status || "ok"} />
          </button>
        ))}
      </section>
    </main>
  );
}

function ChartDot(props) {
  const { cx, cy, payload } = props;
  const status = statusInfo(payload.status).className;
  const fill = status === "violation" ? "#ef4444" : status === "warning" ? "#f59e0b" : "#2563eb";
  const radius = status === "ok" ? 3 : 5.4;
  return <circle cx={cx} cy={cy} r={radius} fill={fill} stroke="#ffffff" strokeWidth={status === "ok" ? 0 : 1.5} />;
}

function qspInterpretation(chart) {
  const issues = chart?.issues || [];
  const issueKeys = issues.map((issue) => issue.rule_key);
  if (!chart) {
    return {
      main: "Carte en attente de données.",
      mean: "La moyenne X̄ permet de détecter un décentrage du procédé.",
      range: "L'étendue R permet de détecter une dégradation de la dispersion.",
      action: "Attendre le prochain prélèvement.",
    };
  }
  if (chart.chart_type === "trend") {
    return {
      main: `${chart.parameter_name} suivi comme covariable de procédé.`,
      mean: "La tendance aide à expliquer une dérive du volume sans être une carte de conformité produit.",
      range: "Pas de carte R pour cet indicateur ; on surveille surtout le sens et la persistance de la dérive.",
      action: chart.parameter_id?.includes("viscosity")
        ? "Comparer viscosité estimée, pression et volume ; ajuster la compensation pression si le volume dérive."
        : "Comparer avec le volume net et la viscosité estimée avant d'agir sur le réglage.",
    };
  }
  if (chart.chart_type !== "Xbar_R") {
    return {
      main: issues[0]?.label || "Procédé sous contrôle sur la carte attribut.",
      mean: "La carte attribut surveille un nombre ou un taux de défauts.",
      range: "Pas de carte R pour ce paramètre.",
      action: issues.length ? "Isoler les produits récents et vérifier la cause indiquée." : "Poursuivre la surveillance.",
    };
  }
  if (issueKeys.includes("range_control_limit")) {
    return {
      main: "La dispersion augmente sur la carte R.",
      mean: "La moyenne peut encore sembler correcte, mais la variabilité se dégrade.",
      range: "Dans le cours QSP, une étendue hors limite indique une chute de capabilité.",
      action: "Stopper ou sécuriser le flux, chercher la cause 5M, puis refaire un prélèvement.",
    };
  }
  if (issueKeys.includes("one_point_control_limit")) {
    return {
      main: "Un point sort des limites de contrôle.",
      mean: "La carte X̄ signale un décentrage probable du réglage.",
      range: "Contrôler aussi R pour vérifier que la dispersion ne s'est pas dégradée.",
      action: "Régler le procédé de l'écart avec la cible puis tracer un nouveau point.",
    };
  }
  if (issueKeys.includes("same_side_target")) {
    return {
      main: "Plusieurs points restent du même côté de la cible.",
      mean: "Le procédé est probablement décentré même sans point hors limite.",
      range: "Si R reste stable, le problème est plutôt un réglage de moyenne.",
      action: "Chercher l'origine du décentrage et recaler vers la cible.",
    };
  }
  if (issueKeys.includes("monotonic_trend")) {
    return {
      main: "Une tendance croissante ou décroissante apparaît.",
      mean: "La carte X̄ anticipe une dérive avant le hors-tolérance.",
      range: "Surveiller R pour distinguer dérive de réglage et dispersion.",
      action: "Intervenir si le dernier point approche des limites de contrôle, puis valider dans le tiers central.",
    };
  }
  return {
    main: "Oscillation normale autour de la cible.",
    mean: "La carte X̄ ne montre pas de décentrage significatif.",
    range: "La carte R ne montre pas de dégradation de dispersion.",
    action: "Poursuivre la production et le prélèvement.",
  };
}

function asFiniteNumber(value) {
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function compactNumbers(values, digits = 6) {
  const seen = new Set();
  return values
    .map((value) => asFiniteNumber(value))
    .filter((value) => value !== null)
    .map((value) => Number(value.toFixed(digits)))
    .filter((value) => {
      if (seen.has(value)) return false;
      seen.add(value);
      return true;
    });
}

function controlChartReferences(limits, range = false) {
  if (range) {
    return [
      { key: "target", label: "R barre", shortLabel: "R̄", value: limits?.target, kind: "target" },
      { key: "upper_control", label: "LSC", shortLabel: "LSC", value: limits?.upper_control, kind: "control" },
      { key: "lower_control", label: "LIC", shortLabel: "LIC", value: limits?.lower_control, kind: "control" },
    ];
  }

  return [
    { key: "upper_spec", label: "Limite sup. de tolérance", shortLabel: "LST", value: limits?.upper_spec, kind: "tolerance" },
    { key: "upper_control", label: "Limite sup. de contrôle", shortLabel: "LSC", value: limits?.upper_control, kind: "control" },
    { key: "target", label: "Cible", shortLabel: "Cible", value: limits?.target, kind: "target" },
    { key: "lower_control", label: "Limite inf. de contrôle", shortLabel: "LIC", value: limits?.lower_control, kind: "control" },
    { key: "lower_spec", label: "Limite inf. de tolérance", shortLabel: "LIT", value: limits?.lower_spec, kind: "tolerance" },
  ];
}

function controlChartDomain(data, limits, range = false) {
  const values = [
    ...(data || []).map((point) => point.value),
    ...controlChartReferences(limits, range).map((reference) => reference.value),
  ]
    .map(Number)
    .filter(Number.isFinite);

  if (!values.length) return range ? [0, "auto"] : ["auto", "auto"];

  let min = Math.min(...values);
  let max = Math.max(...values);
  if (range) min = Math.min(0, min);

  const targetMagnitude = Math.max(Math.abs(Number(limits?.target) || 0), 1);
  const spread = Math.max(max - min, targetMagnitude * 0.01);
  const padding = spread * 0.14;
  const lower = range ? Math.max(0, min - padding) : min - padding;
  const upper = max + padding;

  return [lower, upper];
}

function controlChartTicks(limits, range = false) {
  return compactNumbers(controlChartReferences(limits, range).map((reference) => reference.value)).sort((a, b) => a - b);
}

function CourseChartLegend({ limits, unit, range = false }) {
  const rows = controlChartReferences(limits, range);
  const visibleRows = range ? rows.filter((item) => item.value !== null && item.value !== undefined) : rows;

  return (
    <div className="course-chart-legend" aria-label="Repères de la carte de contrôle">
      {visibleRows.map((item) => {
        const missing = item.value === null || item.value === undefined;
        return (
          <span className={`${item.kind}${missing ? " missing" : ""}`} key={item.key}>
            <small>{item.shortLabel}</small>
            <strong>{missing ? "N/A" : displayValue(item.value, unit)}</strong>
          </span>
        );
      })}
    </div>
  );
}

function ToleranceIntervalMarker({ lower, upper, yAxisMap, offset }) {
  const lowerValue = asFiniteNumber(lower);
  const upperValue = asFiniteNumber(upper);
  const yAxis = yAxisMap ? Object.values(yAxisMap)[0] : null;
  if (lowerValue === null || upperValue === null || !yAxis?.scale || !offset) return null;

  const yTop = yAxis.scale(upperValue);
  const yBottom = yAxis.scale(lowerValue);
  if (!Number.isFinite(yTop) || !Number.isFinite(yBottom) || Math.abs(yBottom - yTop) < 26) return null;

  const x = offset.left + 18;
  const yMiddle = (yTop + yBottom) / 2;

  return (
    <g className="it-annotation" aria-label="Intervalle de tolérance">
      <line x1={x} x2={x} y1={yTop} y2={yBottom} />
      <path d={`M ${x - 5} ${yTop + 8} L ${x} ${yTop} L ${x + 5} ${yTop + 8}`} />
      <path d={`M ${x - 5} ${yBottom - 8} L ${x} ${yBottom} L ${x + 5} ${yBottom - 8}`} />
      <text x={x + 9} y={yMiddle} dominantBaseline="middle">
        IT
      </text>
    </g>
  );
}

function ControlChart({ title, data, limits, unit, range = false, height = 300 }) {
  const stroke = range ? "#334155" : "#1d4ed8";
  const targetLabel = range ? `R barre = ${displayMetric(limits?.target, 3)}` : `Cible = ${displayMetric(limits?.target, 3)}`;
  const yDomain = controlChartDomain(data, limits, range);
  const yTicks = controlChartTicks(limits, range);
  const references = controlChartReferences(limits, range).filter((reference) => reference.value !== null && reference.value !== undefined);
  const showToleranceInterval = !range && limits?.lower_spec !== null && limits?.lower_spec !== undefined && limits?.upper_spec !== null && limits?.upper_spec !== undefined;

  return (
    <section className={`chart-section ${range ? "range-chart" : "mean-chart"}`}>
      <div className="chart-title">
        <div>
          <span className="chart-kicker">{range ? "Carte R · surveille la dispersion" : "Carte X̄ · surveille le réglage"}</span>
          <h2>{title}</h2>
        </div>
        <CourseChartLegend limits={limits} unit={unit} range={range} />
      </div>
      <div className="chart-box">
        {data?.length ? (
          <ResponsiveContainer width="100%" height={height}>
            <LineChart data={data} margin={{ top: 18, right: 150, bottom: 10, left: 6 }}>
              <CartesianGrid strokeDasharray="4 4" stroke="#d7dee8" vertical />
              <XAxis
                dataKey="index"
                tickLine={{ stroke: "#94a3b8" }}
                axisLine={{ stroke: "#64748b" }}
                tick={{ fill: "#475569", fontSize: 12, fontWeight: 700 }}
                label={{ value: "Sous-groupe", position: "insideBottom", offset: -8, fill: "#64748b", fontSize: 12, fontWeight: 800 }}
              />
              <YAxis
                tickLine={{ stroke: "#94a3b8" }}
                axisLine={{ stroke: "#64748b" }}
                tick={{ fill: "#475569", fontSize: 12, fontWeight: 700 }}
                tickFormatter={(value) => displayMetric(value, 3)}
                ticks={yTicks.length ? yTicks : undefined}
                width={62}
                domain={yDomain}
              />
              <Tooltip
                formatter={(value) => displayValue(value, unit)}
                labelFormatter={(label, rows) => {
                  const item = rows?.[0]?.payload;
                  return `Sous-groupe ${label}${item?.timestamp ? ` · ${formatTime(item.timestamp)}` : ""}`;
                }}
              />
              {showToleranceInterval && <Customized component={(props) => <ToleranceIntervalMarker {...props} lower={limits.lower_spec} upper={limits.upper_spec} />} />}
              {references.map((reference) => {
                const isTarget = reference.kind === "target";
                const referenceColor = reference.kind === "control" ? "#ef4444" : reference.kind === "tolerance" ? "#111827" : range ? "#334155" : "#2563eb";
                const labelValue = reference.key === "target" ? targetLabel : `${reference.shortLabel} = ${displayMetric(reference.value, 3)}`;
                return (
                  <ReferenceLine
                    key={reference.key}
                    y={reference.value}
                    stroke={referenceColor}
                    strokeDasharray={isTarget ? "6 5" : undefined}
                    strokeWidth={reference.kind === "tolerance" ? 1.7 : 2}
                    label={{
                      value: labelValue,
                      position: reference.key === "target" ? "insideLeft" : "right",
                      fill: referenceColor,
                      fontSize: 12,
                      fontWeight: 800,
                    }}
                  />
                );
              })}
              <Line type="linear" dataKey="value" stroke={stroke} strokeWidth={2.6} dot={<ChartDot />} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="empty-chart">En attente de données</div>
        )}
      </div>
      <div className="chart-footer">
        <span>{data?.length || 0} sous-groupes{range ? " · carte R" : ` · prélèvement n=${data?.at(-1)?.raw_count || "—"}`}</span>
        <span>Dernier : {formatTime(data?.at(-1)?.timestamp)}</span>
      </div>
    </section>
  );
}

function CourseControlSummary({ chart }) {
  const interpretation = qspInterpretation(chart);
  if (chart?.chart_type !== "Xbar_R") return null;
  return (
    <section className="course-summary-panel">
      <div>
        <span className="eyebrow">Cours MSP · Shewhart</span>
        <h2>Carte moyenne-étendue</h2>
        <p>X̄ surveille le réglage. R surveille la dispersion. Objectif : détecter la dérive avant le hors-tolérance.</p>
      </div>
      <div className="course-summary-read">
        <strong>{interpretation.main}</strong>
        <span>{interpretation.action}</span>
      </div>
      <div className="formula-strip compact">
        <code>X̄ = moyenne</code>
        <code>R = max - min</code>
        <code>Lim X̄ = cible ± A2.R̄</code>
        <code>Lim R = D3/D4.R̄</code>
      </div>
    </section>
  );
}

function OperatorSummary({ chart }) {
  const latest = chart?.points?.at(-1);
  const issue = chart?.issues?.[0];
  const guidance = chart?.spec?.guidance || {};
  const interpretation = qspInterpretation(chart);
  return (
    <section className={`operator-panel ${statusInfo(chart?.status).className}`}>
      <div>
        <span className="eyebrow">Consigne opérateur</span>
        <h2>{chart?.parameter_name}</h2>
      </div>
      <StatusBadge status={chart?.status || "ok"} />
      <div className="large-reading">{displayValue(latest?.value, chart?.unit)}</div>
      <div className="metric-row">
        <span>Cible</span>
        <strong>{displayValue(chart?.limits?.target, chart?.unit)}</strong>
      </div>
      <div className="metric-row">
        <span>Lim inf. / sup. contrôle</span>
        <strong>
          {displayValue(chart?.limits?.lower_control, chart?.unit)} / {displayValue(chart?.limits?.upper_control, chart?.unit)}
        </strong>
      </div>
      <div className="metric-row">
        <span>LI / LS tolérance</span>
        <strong>
          {displayValue(chart?.limits?.lower_spec, chart?.unit)} / {displayValue(chart?.limits?.upper_spec, chart?.unit)}
        </strong>
      </div>
      <div className="operator-instruction">
        <small>Ce qui se passe</small>
        <strong>{issue ? issue.label : interpretation.main}</strong>
        <small>Cause probable</small>
        <span>{guidance.cause || interpretation.mean}</span>
        <small>Action à mener</small>
        <span>{issue ? interpretation.action : guidance.action || interpretation.action}</span>
      </div>
    </section>
  );
}

function capabilityBreakdown(chart) {
  const capability = chart?.capability || {};
  const limits = chart?.limits || {};
  const rangeLimits = chart?.range_limits || {};
  const coefficients = chart?.coefficients || {};
  const target = asFiniteNumber(limits.target);
  const lowerControl = asFiniteNumber(limits.lower_control);
  const upperControl = asFiniteNumber(limits.upper_control);
  const lowerSpec = asFiniteNumber(limits.lower_spec);
  const upperSpec = asFiniteNumber(limits.upper_spec);
  const rbar = asFiniteNumber(capability.r_bar ?? rangeLimits.target);
  const sigmaCt = asFiniteNumber(capability.sigma_ct ?? capability.sigma_short_term);
  const sigmaLt = asFiniteNumber(capability.sigma_lt ?? capability.sigma_long_term);
  const mu = asFiniteNumber(capability.x_bar ?? capability.mean);
  const a2FromLimits = rbar && upperControl !== null && target !== null ? (upperControl - target) / rbar : null;
  const a2 = asFiniteNumber(coefficients.A2 ?? coefficients.a2) ?? asFiniteNumber(a2FromLimits);
  const d2FromSigma = sigmaCt && rbar ? rbar / sigmaCt : null;
  const d2 = asFiniteNumber(coefficients.D2 ?? coefficients.d2) ?? asFiniteNumber(d2FromSigma);
  const it = upperSpec !== null && lowerSpec !== null ? upperSpec - lowerSpec : null;
  const cpkUpperCt = upperSpec !== null && mu !== null && sigmaCt ? (upperSpec - mu) / (3 * sigmaCt) : null;
  const cpkLowerCt = lowerSpec !== null && mu !== null && sigmaCt ? (mu - lowerSpec) / (3 * sigmaCt) : null;
  const ppkUpperLt = upperSpec !== null && mu !== null && sigmaLt ? (upperSpec - mu) / (3 * sigmaLt) : null;
  const ppkLowerLt = lowerSpec !== null && mu !== null && sigmaLt ? (mu - lowerSpec) / (3 * sigmaLt) : null;

  return {
    target,
    lowerControl,
    upperControl,
    lowerSpec,
    upperSpec,
    rbar,
    sigmaCt,
    sigmaLt,
    mu,
    a2,
    d2,
    it,
    cp: it !== null && sigmaCt ? it / (6 * sigmaCt) : null,
    pp: it !== null && sigmaLt ? it / (6 * sigmaLt) : null,
    cpk:
      cpkUpperCt !== null && cpkLowerCt !== null
        ? Math.min(cpkUpperCt, cpkLowerCt)
        : cpkLowerCt !== null
          ? cpkLowerCt
          : cpkUpperCt,
    ppk:
      ppkUpperLt !== null && ppkLowerLt !== null
        ? Math.min(ppkUpperLt, ppkLowerLt)
        : ppkLowerLt !== null
          ? ppkLowerLt
          : ppkUpperLt,
    cpkUpperCt,
    cpkLowerCt,
    ppkUpperLt,
    ppkLowerLt,
  };
}

function CalcValue({ label, value, unit = "", digits = 4 }) {
  return (
    <span>
      <small>{label}</small>
      <strong>{value === null || value === undefined ? "—" : `${displayMetric(value, digits)}${unit ? ` ${unit}` : ""}`}</strong>
    </span>
  );
}

function CalculationDetails({ chart }) {
  const values = capabilityBreakdown(chart);
  const unit = chart?.unit || "";
  const isXbarR = chart?.chart_type === "Xbar_R";
  const hasBilateralSpecs = values.lowerSpec !== null && values.upperSpec !== null;
  const hasLowerOnly = values.lowerSpec !== null && values.upperSpec === null;
  const hasUpperOnly = values.upperSpec !== null && values.lowerSpec === null;

  return (
    <details className="calculation-details">
      <summary>
        <span>
          <Calculator size={18} />
          <strong>Détails des calculs</strong>
        </span>
        <small>Formules carte X̄/R et capabilité</small>
        <ChevronDown size={18} />
      </summary>
      <div className="calculation-body">
        <section className="calc-card">
          <h3>Carte de contrôle des moyennes</h3>
          {isXbarR ? (
            <>
              <div className="calc-values">
                <CalcValue label="Cible" value={values.target} unit={unit} />
                <CalcValue label="R̄" value={values.rbar} unit={unit} />
                <CalcValue label="A2" value={values.a2} />
                <CalcValue label="D2" value={values.d2} />
              </div>
              <div className="calc-formulas">
                <code>LSC X̄ = cible + A2 × R̄</code>
                <code>
                  LSC X̄ = {displayMetric(values.target, 4)} + {displayMetric(values.a2, 4)} × {displayMetric(values.rbar, 4)} ={" "}
                  {displayMetric(values.upperControl, 4)} {unit}
                </code>
                <code>LIC X̄ = cible - A2 × R̄</code>
                <code>
                  LIC X̄ = {displayMetric(values.target, 4)} - {displayMetric(values.a2, 4)} × {displayMetric(values.rbar, 4)} ={" "}
                  {displayMetric(values.lowerControl, 4)} {unit}
                </code>
              </div>
            </>
          ) : (
            <p>Ce paramètre n'utilise pas une carte moyenne-étendue X̄/R.</p>
          )}
        </section>

        <section className="calc-card">
          <h3>Capabilité</h3>
          <div className="calc-values">
            <CalcValue label="μ observée" value={values.mu} unit={unit} />
            <CalcValue label="σ court terme" value={values.sigmaCt} unit={unit} />
            <CalcValue label="σ long terme" value={values.sigmaLt} unit={unit} />
            <CalcValue label="IT = LST - LIT" value={values.it} unit={unit} />
          </div>
          <div className="calc-formulas">
            {hasBilateralSpecs && (
              <>
                <code>Cp = IT / (6 × σCT) = {displayMetric(values.cp, 4)}</code>
                <code>Cpk = min((LST - μ) / (3 × σCT), (μ - LIT) / (3 × σCT)) = {displayMetric(values.cpk, 4)}</code>
                <code>Pp = IT / (6 × σLT) = {displayMetric(values.pp, 4)}</code>
                <code>Ppk = min((LST - μ) / (3 × σLT), (μ - LIT) / (3 × σLT)) = {displayMetric(values.ppk, 4)}</code>
              </>
            )}
            {hasLowerOnly && (
              <>
                <code>Tolérance unilatérale basse : Cp bilatéral non calculé.</code>
                <code>Cpk bas = (μ - LIT) / (3 × σCT) = {displayMetric(values.cpkLowerCt, 4)}</code>
                <code>Ppk bas = (μ - LIT) / (3 × σLT) = {displayMetric(values.ppkLowerLt, 4)}</code>
              </>
            )}
            {hasUpperOnly && (
              <>
                <code>Tolérance unilatérale haute : Cp bilatéral non calculé.</code>
                <code>Cpk haut = (LST - μ) / (3 × σCT) = {displayMetric(values.cpkUpperCt, 4)}</code>
                <code>Ppk haut = (LST - μ) / (3 × σLT) = {displayMetric(values.ppkUpperLt, 4)}</code>
              </>
            )}
            {!hasBilateralSpecs && !hasLowerOnly && !hasUpperOnly && <code>Capabilité non calculée : aucune limite de tolérance configurée.</code>}
          </div>
        </section>
      </div>
    </details>
  );
}

function CapabilityPanel({ chart }) {
  const capability = chart?.capability || {};
  const cpkValue = capability.Cpk_bas ?? capability.Cpk ?? capability.Cpk_haut;
  const ppkValue = capability.Ppk_bas ?? capability.Ppk ?? capability.Ppk_haut;
  const cpkLabel = capability.Cpk_bas !== undefined ? "CPK BAS (CT)" : capability.Cpk_haut !== undefined ? "CPK HAUT (CT)" : "CPK (CT)";
  const ppkLabel = capability.Ppk_bas !== undefined ? "PPK BAS (LT)" : capability.Ppk_haut !== undefined ? "PPK HAUT (LT)" : "PPK (LT)";
  const cards = [
    { label: cpkLabel, value: cpkValue, sub: capabilityLabel(cpkValue), className: capabilityClass(cpkValue) },
    { label: ppkLabel, value: ppkValue, sub: capabilityLabel(ppkValue), className: capabilityClass(ppkValue) },
    { label: "PPM ESTIMÉ", value: capability.ppm_estimated, sub: (capability.ppm_estimated ?? 999999) <= 66 ? "Excellent" : "À surveiller", className: (capability.ppm_estimated ?? 999999) <= 66 ? "ok" : "warning", digits: 0 },
  ];

  return (
    <section className="capability-panel">
      <h2>Indicateurs de capabilité</h2>
      <div className="capability-cards">
        {cards.map((card) => (
          <span className={`capability-card ${card.className}`} key={card.label}>
            <small>{card.label}</small>
            <strong>{displayMetric(card.value, card.digits ?? 3)}</strong>
            <em>{card.sub}</em>
          </span>
        ))}
      </div>
      <div className="capability-strip">
        <span>
          <small>X̄ global</small>
          <strong>{displayMetric(capability.x_bar ?? capability.mean, 4)}</strong>
        </span>
        <span>
          <small>R̄</small>
          <strong>{displayMetric(capability.r_bar, 4)}</strong>
        </span>
        <span>
          <small>σ CT</small>
          <strong>{displayMetric(capability.sigma_ct ?? capability.sigma_short_term, 4)}</strong>
        </span>
        <span>
          <small>σ LT</small>
          <strong>{displayMetric(capability.sigma_lt ?? capability.sigma_long_term, 4)}</strong>
        </span>
        <span>
          <small>N mesures</small>
          <strong>{displayInteger(capability.n_measurements)}</strong>
        </span>
      </div>
      <div className="capability-legend">
        <span className="swatch violation" /> <strong>&lt; 1,00</strong> Non capable
        <span className="swatch warning" /> <strong>1,00-1,33</strong> Juste capable
        <span className="swatch ok" /> <strong>≥ 1,33</strong> Capable
        <span className="swatch strong" /> <strong>≥ 1,67</strong> Très capable
      </div>
      <div className="ppm-reference">
        <h3>Référence PPM (parties par million hors tolérances)</h3>
        <table>
          <thead>
            <tr>
              <th>Cpk</th>
              <th>PPM</th>
              <th>% rejeté</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>1,00</td>
              <td>2 700</td>
              <td>0,27 %</td>
            </tr>
            <tr>
              <td>1,33</td>
              <td>66</td>
              <td>0,0066 %</td>
            </tr>
            <tr>
              <td>1,67</td>
              <td>0,57</td>
              <td>0,000057 %</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}

function RulesDetectionPanel({ chart, onRuleChange }) {
  const rules = chart?.rules || [];
  const byKey = Object.fromEntries(rules.map((rule) => [rule.rule_key, rule]));
  const rows = [
    ["R1", "one_point_control_limit", "Point hors limite de contrôle", "Régler le procédé de l'écart avec la cible.", "—"],
    ["R2", "same_side_target", "k points du même côté de la cible", "Chercher l'origine du décentrage et recaler vers la cible.", 7],
    ["R3", "monotonic_trend", "k points consécutifs croissants ou décroissants", "Intervenir si le dernier point approche des limites.", 7],
    ["R4", "two_of_three_outer_zone", "2/3 points dans le tiers externe", "Surveiller une perte de stabilité avant le hors-limite.", 3],
    ["R5", "oscillation", "Oscillation anormale", "Vérifier alternance de causes spéciales ou mesure instable.", 14],
  ];

  return (
    <section className="rules-detection-panel">
      <h2>Règles de détection activées</h2>
      <table>
        <thead>
          <tr>
            <th>Règle</th>
            <th>Lecture cours</th>
            <th>Action de pilotage</th>
            <th>Actif</th>
            <th>Seuil k</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([code, key, description, action, defaultThreshold]) => {
            const rule = byKey[key];
            return (
              <tr key={key}>
                <td>{code}</td>
                <td>{description}</td>
                <td>{action}</td>
                <td>
                  <input
                    type="checkbox"
                    checked={Boolean(rule?.enabled)}
                    disabled={!rule}
                    onChange={(event) => onRuleChange(rule, { enabled: event.target.checked })}
                  />
                </td>
                <td>
                  {defaultThreshold === "—" ? (
                    "—"
                  ) : (
                    <input
                      type="number"
                      min="2"
                      value={rule?.threshold ?? defaultThreshold}
                      disabled={!rule}
                      onChange={(event) => onRuleChange(rule, { threshold: parseDraftValue(event.target.value, "integer") })}
                    />
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

function SimulationPanel({ config, parameterId, refreshChart }) {
  const parameters = flattenParameters(config);
  const [draft, setDraft] = useState({
    parameter_id: parameterId || parameters[0]?.id || "",
    drift_type: "mean_drift",
    severity: 1.3,
    direction: -1,
    duration_points: 20,
  });

  useEffect(() => {
    if (parameterId) setDraft((current) => ({ ...current, parameter_id: parameterId }));
  }, [parameterId]);

  async function submitDrift() {
    await api.addDrift({
      ...draft,
      severity: Number(draft.severity),
      direction: Number(draft.direction),
      duration_points: Number(draft.duration_points),
    });
    await api.tick();
    refreshChart();
  }

  async function clear() {
    await api.resetDrifts();
    refreshChart();
  }

  return (
    <section className="side-section">
      <h2>Simulation</h2>
      <label>
        Paramètre
        <select value={draft.parameter_id} onChange={(event) => setDraft({ ...draft, parameter_id: event.target.value })}>
          {parameters.map((parameter) => (
            <option key={parameter.id} value={parameter.id}>
              {parameter.station_name} · {parameter.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Dérive
        <select value={draft.drift_type} onChange={(event) => setDraft({ ...draft, drift_type: event.target.value })}>
          {DRIFT_TYPES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <div className="form-grid two">
        <label>
          Intensité
          <input value={draft.severity} type="number" step="0.1" onChange={(event) => setDraft({ ...draft, severity: event.target.value })} />
        </label>
        <label>
          Sens
          <select value={draft.direction} onChange={(event) => setDraft({ ...draft, direction: event.target.value })}>
            <option value="-1">Bas</option>
            <option value="1">Haut</option>
          </select>
        </label>
      </div>
      <label>
        Durée points
        <input value={draft.duration_points} type="number" min="1" onChange={(event) => setDraft({ ...draft, duration_points: event.target.value })} />
      </label>
      <div className="button-row">
        <button className="primary" onClick={submitDrift}>
          <Zap size={17} />
          Déclencher
        </button>
        <button onClick={clear}>
          <RefreshCw size={17} />
          Reset
        </button>
      </div>
    </section>
  );
}

function ChartView({ config, status, route, role, setRoute, refresh }) {
  const activeFormatId = status?.active_format_id || config?.settings?.active_format_id;
  const parameter = findParameter(config, route.parameterId);
  const station = (status?.workstations || config?.workstations || []).find((item) => item.id === route.stationId);
  const [chart, setChart] = useState(null);
  const [loading, setLoading] = useState(false);
  const [historyLimit, setHistoryLimit] = useState(50);

  async function refreshChart() {
    if (!route.parameterId || !activeFormatId) return;
    setLoading(true);
    try {
      setChart(await api.getChart(route.parameterId, activeFormatId, historyLimit));
    } finally {
      setLoading(false);
    }
  }

  async function changeRule(rule, patch) {
    if (!rule) return;
    await api.updateRule(rule.id, patch);
    await refresh();
    await refreshChart();
  }

  useEffect(() => {
    refreshChart();
    const timer = window.setInterval(refreshChart, 2500);
    return () => window.clearInterval(timer);
  }, [route.parameterId, activeFormatId, historyLimit]);

  if (!parameter) return null;

  return (
    <main className="chart-view">
      <button className="back-button" onClick={() => setRoute({ type: "station", stationId: route.stationId })}>
        <ArrowLeft size={17} />
        {station?.name || "Poste"}
      </button>

      <section className="chart-header">
        <div>
          <span className="eyebrow">{station?.name}</span>
          <h1>{parameter.name}</h1>
          <p>{parameter.notes}</p>
        </div>
        <div className="chart-actions">
          <label className="history-select">
            Historique
            <select value={historyLimit} onChange={(event) => setHistoryLimit(Number(event.target.value))}>
              {[20, 50, 100, 200].map((value) => (
                <option value={value} key={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
          <StatusBadge status={chart?.status || "ok"} />
          <button className="icon-button" onClick={refreshChart} title="Rafraîchir la carte">
            <RefreshCw size={18} className={loading ? "spin" : ""} />
          </button>
        </div>
      </section>

      <div className="chart-layout">
        <div className="chart-main">
          <CourseControlSummary chart={chart} />
          <ControlChart
            title={parameter.chart_type === "Xbar_R" ? "Moyennes" : "Carte de contrôle"}
            data={chart?.points || []}
            limits={chart?.limits}
            unit={chart?.unit}
            height={250}
          />
          {parameter.chart_type === "Xbar_R" && (
            <ControlChart
              title="Étendues"
              data={chart?.range_points || []}
              limits={chart?.range_limits}
              unit={chart?.unit}
              range
              height={180}
            />
          )}
          <CalculationDetails chart={chart} />
          {role === "quality" && <CapabilityPanel chart={chart} />}
          {role === "quality" && <RulesDetectionPanel chart={chart} onRuleChange={changeRule} />}
        </div>

        <aside className="chart-side">
          <OperatorSummary chart={chart} />
          {role === "quality" && (
            <>
              <SimulationPanel config={config} parameterId={route.parameterId} refreshChart={async () => { await refresh(); await refreshChart(); }} />
            </>
          )}
        </aside>
      </div>
    </main>
  );
}

function ConfigPanel({ config, status, applyConfig }) {
  const activeFormatId = status?.active_format_id || config?.settings?.active_format_id;
  const [expandedStations, setExpandedStations] = useState({ filling: true });
  const [expandedParameters, setExpandedParameters] = useState({ filling_volume: true });
  const [specDrafts, setSpecDrafts] = useState({});
  const [showStationForm, setShowStationForm] = useState(false);
  const [newStation, setNewStation] = useState({ name: "", display_order: (config?.workstations?.length || 0) + 1 });
  const [addingParameterFor, setAddingParameterFor] = useState(null);
  const [newParameter, setNewParameter] = useState({
    name: "",
    unit: "",
    chart_type: "Xbar_R",
    tolerance: "Bilatérale",
  });

  function toggleStation(stationId) {
    setExpandedStations((current) => ({ ...current, [stationId]: !current[stationId] }));
  }

  function toggleParameter(parameterId) {
    setExpandedParameters((current) => ({ ...current, [parameterId]: !current[parameterId] }));
  }

  function specFor(parameter, formatId) {
    return parameter.specs?.find((item) => item.format_id === formatId);
  }

  function fieldValue(spec, field) {
    const draft = specDrafts[spec.id] || {};
    if (field === "frequency_min") {
      return draft[field] ?? frequencyToMinutes(spec.sample_frequency);
    }
    return draft[field] ?? spec[field] ?? "";
  }

  function updateSpecDraft(specId, field, value) {
    setSpecDrafts((current) => ({ ...current, [specId]: { ...(current[specId] || {}), [field]: value } }));
  }

  async function saveSpec(spec) {
    const draft = specDrafts[spec.id] || {};
    const frequency = draft.frequency_min ?? frequencyToMinutes(spec.sample_frequency);
    const body = {
      target: parseDraftValue(draft.target ?? spec.target, "number"),
      lower_spec: parseDraftValue(draft.lower_spec ?? spec.lower_spec, "number"),
      upper_spec: parseDraftValue(draft.upper_spec ?? spec.upper_spec, "number"),
      subgroup_size: parseDraftValue(draft.subgroup_size ?? spec.subgroup_size, "integer"),
      sample_frequency: frequency ? `${frequency} min` : null,
      hard_lower_spec: spec.hard_lower_spec ?? null,
      hard_upper_spec: spec.hard_upper_spec ?? null,
      simulation: spec.simulation || {},
      guidance: spec.guidance || {},
    };
    applyConfig(await api.updateSpec(spec.id, body));
  }

  async function createStation() {
    if (!newStation.name.trim()) return;
    const body = {
      id: slugify(newStation.name),
      name: newStation.name.trim(),
      display_order: Number(newStation.display_order || (config.workstations.length + 1)),
      description: "",
      icon: "factory",
    };
    applyConfig(await api.createWorkstation(body));
    setExpandedStations((current) => ({ ...current, [body.id]: true }));
    setShowStationForm(false);
    setNewStation({ name: "", display_order: config.workstations.length + 2 });
  }

  async function createParameter(station) {
    if (!newParameter.name.trim()) return;
    const chartType = newParameter.chart_type;
    const isAttribute = ["p", "np", "c"].includes(chartType);
    const id = `${station.id}_${slugify(newParameter.name)}`;
    const body = {
      id,
      workstation_id: station.id,
      name: newParameter.name.trim(),
      kind: isAttribute ? "attribute" : "variable",
      chart_type: chartType,
      unit: newParameter.unit || null,
      display_order: (station.parameters?.length || 0) + 1,
      notes: "",
      target: chartType === "Xbar_R" ? 0 : null,
      lower_spec: null,
      upper_spec: newParameter.tolerance === "Unilatérale haute" ? null : null,
      subgroup_size: chartType === "Xbar_R" ? 5 : 50,
      sample_frequency: "30 min",
    };
    applyConfig(await api.createParameter(body));
    setExpandedParameters((current) => ({ ...current, [id]: true }));
    setAddingParameterFor(null);
    setNewParameter({ name: "", unit: "", chart_type: "Xbar_R", tolerance: "Bilatérale" });
  }

  return (
    <main className="config-view">
      <section className="detail-heading">
        <div>
          <span className="eyebrow">Qualité</span>
          <h1>Configuration — Mode qualiticien</h1>
          <p>Modifiez les postes, paramètres et spécifications directement depuis cette interface. Aucune modification du code source n'est nécessaire.</p>
        </div>
        <SlidersHorizontal size={32} />
      </section>

      <section className="config-tree">
        <div className="line-banner">
          <strong>Ligne : Ligne Savon Liquide</strong>
          <button onClick={() => setShowStationForm((current) => !current)}>
            <CirclePlus size={17} />
            Ajouter un poste
          </button>
        </div>

        {showStationForm && (
          <div className="inline-form">
            <label>
              Nom du poste
              <input value={newStation.name} onChange={(event) => setNewStation({ ...newStation, name: event.target.value })} />
            </label>
            <label>
              Ordre
              <input type="number" value={newStation.display_order} onChange={(event) => setNewStation({ ...newStation, display_order: event.target.value })} />
            </label>
            <button className="primary" onClick={createStation}>
              Créer
            </button>
            <button onClick={() => setShowStationForm(false)}>Annuler</button>
          </div>
        )}

        {(config.workstations || []).map((station) => {
          const stationOpen = Boolean(expandedStations[station.id]);
          return (
            <div className="station-tree" key={station.id}>
              <button className="tree-row station-level" onClick={() => toggleStation(station.id)}>
                {stationOpen ? <ChevronDown size={18} /> : <ChevronRight size={18} />}
                <strong>{station.name}</strong>
                <span>Ordre : {station.display_order}</span>
              </button>

              {stationOpen && (
                <div className="tree-children">
                  <button className="outline-small" onClick={() => setAddingParameterFor(addingParameterFor === station.id ? null : station.id)}>
                    <CirclePlus size={15} />
                    Ajouter un paramètre
                  </button>

                  {addingParameterFor === station.id && (
                    <div className="inline-form parameter-form">
                      <label>
                        Nom
                        <input value={newParameter.name} onChange={(event) => setNewParameter({ ...newParameter, name: event.target.value })} />
                      </label>
                      <label>
                        Unité
                        <input value={newParameter.unit} onChange={(event) => setNewParameter({ ...newParameter, unit: event.target.value })} />
                      </label>
                      <label>
                        Type de carte
                        <select value={newParameter.chart_type} onChange={(event) => setNewParameter({ ...newParameter, chart_type: event.target.value })}>
                          {config.schema.chart_types.map((item) => (
                            <option key={item} value={item}>
                              {item}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Tolérance
                        <select value={newParameter.tolerance} onChange={(event) => setNewParameter({ ...newParameter, tolerance: event.target.value })}>
                          <option>Bilatérale</option>
                          <option>Unilatérale basse</option>
                          <option>Unilatérale haute</option>
                        </select>
                      </label>
                      <button className="primary" onClick={() => createParameter(station)}>
                        Créer
                      </button>
                      <button onClick={() => setAddingParameterFor(null)}>Annuler</button>
                    </div>
                  )}

                  {(station.parameters || []).map((parameter) => {
                    const parameterOpen = Boolean(expandedParameters[parameter.id]);
                    return (
                      <div className="parameter-tree" key={parameter.id}>
                        <button className="tree-row parameter-level" onClick={() => toggleParameter(parameter.id)}>
                          {parameterOpen ? <ChevronDown size={17} /> : <ChevronRight size={17} />}
                          <strong>{parameter.name}</strong>
                          <span>{parameter.chart_type} · {parameter.unit || "—"}</span>
                        </button>

                        {parameterOpen && (
                          <div className="spec-panel">
                            <h3>Spécifications par format</h3>
                            <div className="spec-table-wrap">
                              <table className="spec-table">
                                <thead>
                                  <tr>
                                    <th>Format</th>
                                    <th>Cible</th>
                                    <th>TI</th>
                                    <th>TS</th>
                                    <th>n</th>
                                    <th>Fréquence (min)</th>
                                    <th />
                                  </tr>
                                </thead>
                                <tbody>
                                  {config.formats.map((format) => {
                                    const spec = specFor(parameter, format.id);
                                    if (!spec) return null;
                                    const isActive = format.id === activeFormatId;
                                    return (
                                      <tr key={spec.id} className={isActive ? "active-format-row" : ""}>
                                        <td>
                                          Format #{format.display_order} ({format.label})
                                        </td>
                                        {["target", "lower_spec", "upper_spec"].map((field) => (
                                          <td key={field}>
                                            <input
                                              type="number"
                                              step="0.001"
                                              value={fieldValue(spec, field)}
                                              onChange={(event) => updateSpecDraft(spec.id, field, event.target.value)}
                                              onBlur={() => saveSpec(spec)}
                                            />
                                          </td>
                                        ))}
                                        <td>
                                          <input
                                            type="number"
                                            min="2"
                                            max="10"
                                            value={fieldValue(spec, "subgroup_size")}
                                            onChange={(event) => updateSpecDraft(spec.id, "subgroup_size", event.target.value)}
                                            onBlur={() => saveSpec(spec)}
                                          />
                                        </td>
                                        <td>
                                          <input
                                            type="number"
                                            min="1"
                                            value={fieldValue(spec, "frequency_min")}
                                            onChange={(event) => updateSpecDraft(spec.id, "frequency_min", event.target.value)}
                                            onBlur={() => saveSpec(spec)}
                                          />
                                        </td>
                                        <td>
                                          <button className="icon-button" onClick={() => saveSpec(spec)} title="Enregistrer">
                                            <Save size={16} />
                                          </button>
                                        </td>
                                      </tr>
                                    );
                                  })}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </section>
    </main>
  );
}

function NormsPage() {
  const tabs = [
    ["decree", "Décret 78-166", "Métrologie"],
    ["shewhart", "ISO 7870-2", "Shewhart"],
    ["bpf", "ISO 22716", "Cosmétiques BPF"],
    ["attributes", "ISO 2859-1", "Attributs"],
    ["msa", "MSA / Gage R&R", "Mesure"],
  ];
  const [activeTab, setActiveTab] = useState("decree");
  const [rows, setRows] = useState([]);

  useEffect(() => {
    api.getNormsDecree().then(setRows);
  }, []);

  return (
    <main className="norms-view">
      <section className="detail-heading">
        <div>
          <span className="eyebrow">Référentiel</span>
          <h1>Normes & règles QSP</h1>
        </div>
        <BookOpen size={32} />
      </section>

      <section className="norms-panel">
        <div className="norm-tabs">
          {tabs.map(([id, label, subtitle]) => (
            <button className={activeTab === id ? "active" : ""} key={id} onClick={() => setActiveTab(id)}>
              <strong>{label}</strong>
              <small>{subtitle}</small>
            </button>
          ))}
        </div>

        {activeTab === "decree" && (
          <div className="norm-content">
            <h2>Décret n°78-166 du 31/01/1978 — Métrologie des préemballages</h2>
            <div className="info-block">
              Ce décret impose que la <strong>moyenne du lot</strong> ne soit pas inférieure au volume nominal, que le sous-dosage au-delà de l'Erreur Maximale Tolérée soit maîtrisé, et qu'<strong>aucun flacon</strong> ne dépasse deux fois l'EMT.
            </div>
            <table>
              <thead>
                <tr>
                  <th>Format</th>
                  <th>Nominal</th>
                  <th>EMT</th>
                  <th>TU1 (LI légale)</th>
                  <th>TU2 (interdit)</th>
                  <th>Statut</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.format_id}>
                    <td>{row.format_name}</td>
                    <td>{displayMetric(row.nominal, 2)} {row.unit}</td>
                    <td>{displayMetric(row.emt, 2)} {row.unit}</td>
                    <td>{displayMetric(row.tu1, 2)} {row.unit}</td>
                    <td>{displayMetric(row.tu2, 2)} {row.unit}</td>
                    <td className={row.compliant ? "compliant" : "not-compliant"}>
                      {row.compliant ? "✓ TI conforme à TU1" : "✗ TI sous le minimum légal"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="formula-strip">
              <code>Qn ≤ 50 mL → EMT = 9%</code>
              <code>50 &lt; Qn ≤ 100 → EMT = 4,5 mL</code>
              <code>100 &lt; Qn ≤ 200 → EMT = 4,5%</code>
              <code>200 &lt; Qn ≤ 300 → EMT = 9 mL</code>
              <code>300 &lt; Qn ≤ 500 → EMT = 3%</code>
              <code>Qn &gt; 500 → EMT = 15 mL</code>
              <code>TU1 = Qn − EMT</code>
              <code>TU2 = Qn − 2×EMT</code>
            </div>
            <div className="rule-box">
              <h3>Règles appliquées dans l'outil</h3>
              <p>La TI du Volume net est définie au niveau TU1. La carte X̄ surveille la moyenne du procédé. Toute mesure individuelle inférieure à TU2 déclenche une alarme critique. La tolérance volume est unilatérale basse : on suit Cpk_bas plutôt qu'un Cp bilatéral.</p>
            </div>
          </div>
        )}

        {activeTab === "shewhart" && (
          <div className="norm-content">
            <h2>ISO 7870-2 — Cartes de Shewhart</h2>
            <p>Les limites de contrôle sont calculées à partir du procédé : limite sup. X̄ = cible + A2.R̄, limite inf. X̄ = cible − A2.R̄, limite sup. R = D4.R̄ et limite inf. R = D3.R̄. Les zones A/B/C aident à détecter un déréglage avant le hors-limite.</p>
            <p>Règles visibles dans l'outil : R1 point hors limites de contrôle, R2 série du même côté de la cible, R3 tendance monotone, R4 deux points sur trois en zone externe, R5 oscillation anormale.</p>
          </div>
        )}

        {activeTab === "bpf" && (
          <div className="norm-content">
            <h2>ISO 22716 — Cosmétiques BPF</h2>
            <p>La logique BPF attend des contrôles en cours de fabrication tracés, exploitables et reliés aux actions correctives. L'application garde les mesures, alarmes, causes et commentaires pour reconstituer l'historique de production.</p>
          </div>
        )}

        {activeTab === "attributes" && (
          <div className="norm-content">
            <h2>ISO 2859-1 — Contrôle par attributs</h2>
            <p>Les plans NQA définissent une taille d'échantillon et des critères acceptation/rejet, souvent au niveau II normal. Dans l'outil, les cartes p, np et c servent à suivre les défauts d'aspect ou de conformité en continu.</p>
          </div>
        )}

        {activeTab === "msa" && (
          <div className="norm-content">
            <h2>MSA / Gage R&R</h2>
            <p>Un système de mesure est considéré acceptable si %R&R &lt; 10%, conditionnel entre 10% et 30%, et inacceptable au-dessus de 30%. La répétabilité vient de l'instrument, la reproductibilité des opérateurs ou conditions de mesure.</p>
          </div>
        )}
      </section>
    </main>
  );
}

function AlarmsPage() {
  const [filter, setFilter] = useState("");
  const [stats, setStats] = useState({ open: 0, acked: 0, closed: 0, total: 0 });
  const [alarms, setAlarms] = useState([]);
  const [expanded, setExpanded] = useState({});
  const [drafts, setDrafts] = useState({});
  const filters = [
    ["", "Toutes"],
    ["open", "Ouverte"],
    ["acked", "Acquittée"],
    ["closed", "Clôturée"],
  ];
  const statusLabels = { open: "Ouverte", acked: "Acquittée", closed: "Clôturée" };

  async function load() {
    const [nextStats, nextAlarms] = await Promise.all([api.getAlarmStats(), api.getAlarms(filter)]);
    setStats(nextStats);
    setAlarms(nextAlarms);
  }

  useEffect(() => {
    load();
  }, [filter]);

  function updateDraft(alarmId, patch) {
    setDrafts((current) => ({ ...current, [alarmId]: { ...(current[alarmId] || {}), ...patch } }));
  }

  async function patchAlarm(alarm, status) {
    const draft = drafts[alarm.id] || {};
    await api.updateAlarm(alarm.id, {
      status,
      cause: draft.cause ?? alarm.cause ?? "",
      comment: draft.comment ?? alarm.comment ?? "",
    });
    await load();
  }

  return (
    <main className="alarms-view">
      <section className="detail-heading">
        <div>
          <span className="eyebrow">Traçabilité</span>
          <h1>Journal des alarmes</h1>
        </div>
        <Bell size={32} />
      </section>

      <section className="alarm-stats">
        <span className="open"><strong>{stats.open}</strong><small>Ouvertes</small></span>
        <span className="acked"><strong>{stats.acked}</strong><small>Acquittées</small></span>
        <span className="closed"><strong>{stats.closed}</strong><small>Clôturées</small></span>
        <span className="total"><strong>{stats.total}</strong><small>Total</small></span>
      </section>

      <section className="alarm-list-panel">
        <div className="alarm-filters">
          {filters.map(([value, label]) => (
            <button className={filter === value ? "active" : ""} key={value} onClick={() => setFilter(value)}>
              {label}
            </button>
          ))}
        </div>

        <div className="alarm-list">
          {alarms.map((alarm) => {
            const isExpanded = Boolean(expanded[alarm.id]);
            const draft = drafts[alarm.id] || {};
            return (
              <div className="alarm-item" key={alarm.id}>
                <button className="alarm-row" onClick={() => setExpanded((current) => ({ ...current, [alarm.id]: !current[alarm.id] }))}>
                  <span className="alarm-dot" />
                  <span>{formatDateTime(alarm.timestamp)}</span>
                  <strong>{alarm.station_name} — {alarm.parameter_name}</strong>
                  <span>{alarm.description}</span>
                  <em className={`alarm-status ${alarm.status}`}>{statusLabels[alarm.status] || alarm.status}</em>
                  {isExpanded ? <ChevronDown size={17} /> : <ChevronRight size={17} />}
                </button>
                {isExpanded && (
                  <div className="alarm-detail">
                    <label>
                      Cause
                      <select value={draft.cause ?? alarm.cause ?? ""} onChange={(event) => updateDraft(alarm.id, { cause: event.target.value })}>
                        <option value="">—</option>
                        {["Matière", "Machine", "Méthode", "Main-d'œuvre", "Milieu", "Autre"].map((cause) => (
                          <option key={cause} value={cause}>{cause}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Commentaire
                      <textarea value={draft.comment ?? alarm.comment ?? ""} onChange={(event) => updateDraft(alarm.id, { comment: event.target.value })} />
                    </label>
                    <div className="button-row">
                      <button onClick={() => patchAlarm(alarm, "acked")}>Acquitter</button>
                      <button className="primary" onClick={() => patchAlarm(alarm, "closed")}>Clôturer</button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
          {!alarms.length && <div className="empty-chart">Aucune alarme pour ce filtre</div>}
        </div>
      </section>
    </main>
  );
}

function ImportPanel({ config, refresh }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [mapping, setMapping] = useState({
    timestamp: "",
    format_id: "",
    format_label: "",
    workstation_id: "",
    parameter_id: "",
    parameter_name: "",
    value: "",
    defect_count: "",
    sample_size: "",
  });
  const [result, setResult] = useState(null);

  async function chooseFile(event) {
    const nextFile = event.target.files?.[0];
    setFile(nextFile);
    setResult(null);
    if (!nextFile) return;
    const form = new FormData();
    form.append("file", nextFile);
    setPreview(await api.previewImport(form));
  }

  function SelectColumn({ name, label }) {
    return (
      <label>
        {label}
        <select value={mapping[name]} onChange={(event) => setMapping({ ...mapping, [name]: event.target.value })}>
          <option value="">—</option>
          {(preview?.columns || []).map((column) => (
            <option key={column} value={column}>
              {column}
            </option>
          ))}
        </select>
      </label>
    );
  }

  async function commit() {
    const form = new FormData();
    form.append("file", file);
    form.append("mapping_json", JSON.stringify(Object.fromEntries(Object.entries(mapping).filter(([, value]) => value))));
    const response = await api.commitImport(form);
    setResult(response);
    await refresh();
  }

  return (
    <main className="import-view">
      <section className="detail-heading">
        <div>
          <span className="eyebrow">Qualité</span>
          <h1>Import CSV</h1>
        </div>
        <Database size={32} />
      </section>

      <section className="config-section">
        <label className="file-input">
          <Upload size={22} />
          <input type="file" accept=".csv,text/csv" onChange={chooseFile} />
          <span>{file?.name || "Choisir un fichier CSV"}</span>
        </label>

        {preview && (
          <>
            <div className="form-grid four">
              <SelectColumn name="timestamp" label="Horodatage" />
              <SelectColumn name="format_id" label="Format ID" />
              <SelectColumn name="format_label" label="Format libellé" />
              <SelectColumn name="workstation_id" label="Poste ID" />
              <SelectColumn name="parameter_id" label="Paramètre ID" />
              <SelectColumn name="parameter_name" label="Paramètre nom" />
              <SelectColumn name="value" label="Valeur variable" />
              <SelectColumn name="defect_count" label="Défauts attribut" />
              <SelectColumn name="sample_size" label="Taille échantillon" />
            </div>
            <button className="primary" onClick={commit}>
              <PackageCheck size={17} />
              Valider et importer
            </button>
            <div className="preview-table">
              <table>
                <thead>
                  <tr>
                    {preview.columns.map((column) => (
                      <th key={column}>{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.sample_rows.map((row, index) => (
                    <tr key={index}>
                      {preview.columns.map((column) => (
                        <td key={column}>{row[column]}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        {result && (
          <div className={`import-result ${result.valid ? "ok" : "violation"}`}>
            {result.valid ? `${result.created} lignes importées` : `${result.errors.length} erreur(s) détectée(s)`}
            {!result.valid && result.errors.map((error) => <pre key={error.row}>Ligne {error.row}: {error.error}</pre>)}
          </div>
        )}
      </section>
    </main>
  );
}

export default function App() {
  const [config, setConfig] = useState(null);
  const [status, setStatus] = useState(null);
  const [role, setRole] = useState("operator");
  const [route, setRoute] = useState({ type: "home" });
  const activeStation = useMemo(
    () => (status?.workstations || config?.workstations || []).find((station) => station.id === route.stationId),
    [status, config, route.stationId],
  );

  async function refresh() {
    const [nextConfig, nextStatus] = await Promise.all([api.getConfig(), api.getStatus()]);
    setConfig(nextConfig);
    setStatus(nextStatus);
  }

  function applyConfig(nextConfig) {
    setConfig(nextConfig);
    api.getStatus().then(setStatus);
  }

  useEffect(() => {
    refresh();
  }, []);

  useEffect(() => {
    const ws = new WebSocket(api.wsUrl);
    ws.onmessage = (event) => setStatus(JSON.parse(event.data));
    return () => ws.close();
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      api.getStatus().then(setStatus).catch(() => {});
    }, 1600);
    return () => window.clearInterval(timer);
  }, []);

  if (!config || !status) {
    return (
      <div className="loading-screen">
        <Activity size={34} className="spin" />
        Chargement MSP/SPC
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Header config={config} status={status} role={role} setRole={setRole} route={route} setRoute={setRoute} refresh={refresh} />
      {route.type === "home" && <HomeLine status={status} config={config} setRoute={setRoute} role={role} refresh={refresh} />}
      {route.type === "station" && <StationDetail station={activeStation} setRoute={setRoute} />}
      {route.type === "chart" && <ChartView config={config} status={status} route={route} role={role} setRoute={setRoute} refresh={refresh} />}
      {route.type === "config" && role === "quality" && <ConfigPanel config={config} status={status} applyConfig={applyConfig} />}
      {route.type === "norms" && <NormsPage />}
      {route.type === "alarms" && <AlarmsPage />}
      {route.type === "import" && role === "quality" && <ImportPanel config={config} refresh={refresh} />}
    </div>
  );
}
