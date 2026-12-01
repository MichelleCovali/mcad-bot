import { useState } from "react";
import {
  safeReferenceUrl,
  hasCoordinates,
  isHeadquartersReference,
  locationAccuracyLabel,
} from "../data/incidents.js";

function valueText(value) {
  if (value === null || value === undefined || value === "")
    return "Not recorded";
  if (Array.isArray(value)) return value.map(valueText).join("; ");
  if (typeof value === "object") {
    if ("value" in value) return valueText(value.value);
    return JSON.stringify(value, null, 2);
  }
  return String(value);
}
function FieldValue({ value }) {
  const text = valueText(value),
    url = safeReferenceUrl(text);
  return url ? (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {text}
    </a>
  ) : (
    <span>{text}</span>
  );
}

function hasRecordedFact(value) {
  return typeof value === "string" && value.trim() !== "" &&
    !/^(?:unknown|not known|not recorded|n\/?a|[-?])$/i.test(value.trim());
}

export function IncidentDetails({ incident, loading, error, onShowMap, onCopyLink }) {
  const [copyState, setCopyState] = useState("");
  if (loading && !incident) return <p role="status">Loading incident…</p>;
  if (!incident)
    return <p role="alert">{error || "Incident could not be loaded."}</p>;
  const references =
    incident.sources?.filter((source) => safeReferenceUrl(source.url)) ?? [];
  const sourceUrl = safeReferenceUrl(incident.sourceUrl);
  const headquartersReference = isHeadquartersReference(incident);
  const exactDate = incident.datePrecision === "day" ? incident.dateStart : "";
  const dateLabel = exactDate || incident.dateText;
  const keyFacts = [
    ["Victim identity", "victimIdentity"],
    ["Affected system", "affectedSystem"],
    ["Method", "method"],
    ["Impact", hasRecordedFact(incident.impact) ? "impact" : "impactShort"],
    ["Countermeasures", "countermeasures"],
  ].filter(([, key]) => hasRecordedFact(incident[key]));
  const displayedImpact = hasRecordedFact(incident.impact) ? incident.impact : incident.impactShort;
  const originalFields = Object.entries(incident.rawFields ?? {}).filter(([label, value]) =>
    !label.startsWith("_") && !keyFacts.some(([factLabel, key]) => {
      const normalized = label.trim().toLowerCase();
      return (normalized === factLabel.toLowerCase() || (factLabel === "Impact" && normalized === "impact short")) &&
        valueText(value) === valueText(incident[key]);
    }));
  const classification = [
    ["QA", "qa"],
    ["Reference number", "referenceNumber"],
    ["Month", "month"],
    ["Year", "year"],
    ["Year End (blank if same year)", "yearEnd"],
    ["Google Map Location", "googleMapLocation"],
    ["Victim type short", "victimTypeShort"],
    ["Social engineering technique", "socialEngineeringTechnique"],
    ["Malware type", "malwareType"],
    ["Ransomware type", "ransomwareType"],
    ["Attack Pattern", "attackPattern"],
    ["Motive", "motive"],
    ["Motive short", "motiveShort"],
    ["Campaign", "campaign"],
    ["Impact short", "impactShort"],
    ["Threat Actor", "threatActor"],
    ["Additional info", "additionalInfo"],
    ["Reference short", "referenceShort"],
  ].filter(([label, key]) => incident[key] !== null && incident[key] !== undefined && incident[key] !== "" &&
    !(key === "impactShort" && hasRecordedFact(displayedImpact) && displayedImpact === incident[key]) &&
    !originalFields.some(([originalLabel, value]) => originalLabel.trim().toLowerCase() === label.toLowerCase() && valueText(value) === valueText(incident[key])));
  return (
    <div className="incident-details">
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      <h2>{incident.title}</h2>
      <p className="incident-summary">
        {incident.summary || incident.description || "No summary recorded."}
      </p>
      <dl className="detail-fields">
        <dt>Incident date</dt>
        <dd>
          {dateLabel || incident.year || "Not recorded"}
          {!dateLabel &&
          incident.yearEnd &&
          incident.yearEnd !== incident.year
            ? ` – ${incident.yearEnd}`
            : ""}
        </dd>
        {exactDate && incident.dateText && incident.dateText !== exactDate && (
          <>
            <dt>Date as reported</dt>
            <dd>{incident.dateText}</dd>
          </>
        )}
        <dt>Incident location</dt>
        <dd>
          {[headquartersReference ? "" : incident.locationName, incident.incidentCountry]
            .filter(Boolean)
            .join(" · ") || (headquartersReference ? "Site unconfirmed" : "Not recorded")}
        </dd>
        {headquartersReference && incident.locationName && (
          <>
            <dt>Victim headquarters</dt>
            <dd>{incident.locationName}</dd>
          </>
        )}
        <dt>Location accuracy</dt>
        <dd>
          {hasCoordinates(incident)
            ? locationAccuracyLabel(incident.locationPrecision) ||
              "Source coordinate; precision not specified"
            : "Unmapped — no reliable coordinates recorded"}
        </dd>
        <dt>{headquartersReference ? "Headquarters coordinates" : "Coordinates"}</dt>
        <dd>
          {hasCoordinates(incident)
            ? `${incident.latitude}, ${incident.longitude}`
            : "Not recorded"}
        </dd>
        {incident.locationSource && (
          <>
            <dt>{headquartersReference ? "Headquarters source" : "Location source"}</dt>
            <dd>{headquartersReference ? <FieldValue value={incident.locationSource} /> : incident.locationSource}</dd>
          </>
        )}
        <dt>Victim country</dt>
        <dd>{incident.victimCountry || "Not recorded"}</dd>
        <dt>Victim type</dt>
        <dd>{incident.victimType || "Not recorded"}</dd>
        <dt>Impact area</dt>
        <dd>{incident.impactArea || "Not recorded"}</dd>
        <dt>Threat actor country</dt>
        <dd>{incident.attackerCountry || "Not recorded"}</dd>
        {keyFacts.map(([label, key]) => (
          <div className="detail-field" key={key}>
            <dt>{label}</dt>
            <dd><FieldValue value={incident[key]} /></dd>
          </div>
        ))}
      </dl>
      <div className="explorer-detail-actions">
        {hasCoordinates(incident) && (
          <button type="button" onClick={onShowMap}>
            {headquartersReference ? "Show headquarters on map" : "Show on map"}
          </button>
        )}
        {onCopyLink && (
          <button type="button" onClick={async () => {
            try {
              await onCopyLink();
              setCopyState("Link copied");
            } catch {
              setCopyState("Copy the incident link from the address bar.");
            }
          }}>Copy link</button>
        )}
        {copyState && <span role="status">{copyState}</span>}
      </div>
      {incident.updates?.length > 0 && <section className="detail-section">
        <h3>Incident updates</h3>
        <ul>{incident.updates.map((entry, index) => {
          const date = new Date(entry.reportedAt || entry.publishedAt);
          const label = Number.isNaN(date.valueOf()) ? "Verified update" : `Verified update · ${date.toLocaleDateString()}`;
          const sources = (entry.sourceUrls ?? []).map(safeReferenceUrl).filter(Boolean);
          return <li key={entry.candidateId || index}>
            <h4>{label}</h4>
            <p className="incident-summary">{entry.summary}</p>
            {sources.length > 0 && <ul>{sources.map((url) => <li key={url}>
              <a className="reference-link" href={url} target="_blank" rel="noopener noreferrer">{url}</a>
            </li>)}</ul>}
          </li>;
        })}</ul>
      </section>}
      {(sourceUrl || references.length > 0) && (
        <section className="detail-section">
          <h3>References</h3>
          <ul>
            {references.length ? (
              references.map((source, i) => (
                <li key={`${source.url}-${i}`}>
                  <a
                    className="reference-link"
                    href={safeReferenceUrl(source.url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={source.url}
                  >
                    {source.shortName || source.url}
                  </a>
                </li>
              ))
            ) : (
              <li>
                <a className="reference-link" href={sourceUrl} target="_blank" rel="noopener noreferrer">
                  {sourceUrl}
                </a>
              </li>
            )}
          </ul>
        </section>
      )}
      {classification.length > 0 && (
        <details className="detail-section">
          <summary>Classification and record details</summary>
          <dl className="detail-fields">
            {classification.map(([label, key]) => (
                <div className="detail-field" key={key}>
                  <dt>{label}</dt>
                  <dd>
                    <FieldValue value={incident[key]} />
                  </dd>
                </div>
              ))}
          </dl>
        </details>
      )}
      {originalFields.length > 0 && (
        <details className="detail-section">
          <summary>Original record</summary>
          <dl className="detail-fields original-fields">
            {originalFields.map(([label, value]) => (
                <div className="detail-field" key={label}>
                  <dt>{label.trim() || "Unnamed field"}</dt>
                  <dd>
                    <FieldValue value={value} />
                  </dd>
                </div>
              ))}
          </dl>
        </details>
      )}
      {incident.provenance?.length > 0 && (
        <p className="record-provenance">
          Imported source row{incident.provenance.length > 1 ? "s" : ""}:{" "}
          {incident.provenance.map((item) => item.sourceRow).join(", ")}
        </p>
      )}
    </div>
  );
}
