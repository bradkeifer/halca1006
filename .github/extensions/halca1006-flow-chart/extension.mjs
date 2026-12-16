import http from "node:http";
import fs from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { createCanvas, joinSession } from "@github/copilot-sdk/extension";
import declaration from "./extension.json" with { type: "json" };

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const servers = new Map();

async function startServer(instanceId) {
  const existing = servers.get(instanceId);
  if (existing) return existing.url;

  const html = await fs.readFile(path.join(__dirname, "index.html"), "utf8");
  const server = http.createServer((request, response) => {
    if (request.method !== "GET" || (request.url !== "/" && request.url !== "/index.html")) {
      response.writeHead(404, { "content-type": "text/plain" });
      response.end("Not found");
      return;
    }
    response.writeHead(200, { "content-type": "text/html; charset=utf-8" });
    response.end(html);
  });

  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });

  const address = server.address();
  const record = { server, url: `http://127.0.0.1:${address.port}/` };
  servers.set(instanceId, record);
  return record.url;
}

const canvas = declaration.canvases[0];
await joinSession({
  canvases: [
    createCanvas({
      ...canvas,
      actions: [],
      open: async ({ instanceId }) => startServer(instanceId),
      onClose: async ({ instanceId }) => {
        const record = servers.get(instanceId);
        if (record) {
          await new Promise(resolve => record.server.close(resolve));
          servers.delete(instanceId);
        }
      },
    }),
  ],
});
