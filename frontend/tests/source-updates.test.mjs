import assert from "node:assert/strict";
import test, { after, before } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { createServer as createHttpServer } from "node:http";

let server;
let SourceUpdateNotice;
let EvidenceDetails;

before(async () => {
  server = await createServer({
    configFile: false,
    // Attach the unused SSR transport without binding Vite's shared HMR port.
    server: { middlewareMode: true, hmr: { server: createHttpServer() }, watch: null },
    appType: "custom",
    esbuild: { jsx: "automatic" },
    optimizeDeps: { noDiscovery: true, entries: [] },
  });
  ({ SourceUpdateNotice, EvidenceDetails } = await server.ssrLoadModule("/src/components/AdminPanel.jsx"));
});

after(async () => { await server?.close(); });

test("source additions tell reviewers how to retain published facts", () => {
  for (const evidence of [{ sourceOnlyUpdate: true }, { materialUpdate: { kind: "source_update" } }]) {
    const html = renderToStaticMarkup(createElement(SourceUpdateNotice, { candidate: { evidence } }));
    assert.match(html, /Additional source for an existing incident/);
    assert.match(html, /leave factual fields unselected to add sources only/);
  }
  const factual = renderToStaticMarkup(createElement(SourceUpdateNotice, {
    candidate: { evidence: { materialUpdate: { kind: "material_update" } } },
  }));
  assert.equal(factual, "");
});

test("evidence additions have their own timestamp without changing the report check date", () => {
  const html = renderToStaticMarkup(createElement(EvidenceDetails, {
    candidate: { verificationStatus: "needs_review", evidence: {
      checkedAt: "2026-11-23T10:00:00Z", lastEvidenceAddedAt: "2026-11-24T12:00:00Z", sources: [],
    } },
  }));
  assert.match(html, /<dt>Checked<\/dt><dd>2026-11-23T10:00:00Z<\/dd>/);
  assert.match(html, /<dt>Evidence added<\/dt><dd>2026-11-24T12:00:00Z<\/dd>/);
  assert.match(html, /Further evidence needed/);
  assert.match(html, /Open the original reports and check them before publishing/);
  const legacy = renderToStaticMarkup(createElement(EvidenceDetails, {
    candidate: { evidence: { checkedAt: "2026-11-23T10:00:00Z" } },
  }));
  assert.doesNotMatch(legacy, /Evidence added/);
});
