import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { startQrLogin, checkQrStatus } from "./wechat/login.js";
import { loadLatestAccount } from "./wechat/accounts.js";
import { existsSync, readFileSync, readdirSync, unlinkSync } from "node:fs";
import { join } from "node:path";
import { DATA_DIR } from "./constants.js";
import { logger } from "./logger.js";
import { deliverNotify } from "./cli/notify.js";
import { disableQuoteFor } from "./cli/settings.js";
import type { NotifyPayload } from "./cli/types.js";

let QRCode: any;

async function generateQrPng(url: string): Promise<Buffer> {
  if (!QRCode) QRCode = await import("qrcode");
  return QRCode.toBuffer(url, { type: "png", width: 400, margin: 2 });
}

export const API_PORT = 19829;
const PID_FILE = join(DATA_DIR, "daemon.pid");
const ACCOUNTS_DIR = join(DATA_DIR, "accounts");

export interface ApiServerDeps {
  stopMonitor: (channelId?: string) => void;
  startMonitor: (channelId?: string) => Promise<void>;
  listChannels: () => string[];
  removeChannel: (channelId: string) => void;
}

let deps: ApiServerDeps | null = null;

// Cache QR PNG buffers per qrcodeId
const qrImageCache = new Map<string, Buffer>();

function sendJson(res: ServerResponse, data: any, status = 200) {
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
  });
  res.end(JSON.stringify(data));
}

function parseUrl(req: IncomingMessage): { pathname: string; search: URLSearchParams } {
  const full = `http://localhost${req.url}`;
  const u = new URL(full);
  return { pathname: u.pathname, search: u.searchParams };
}

function readBody(req: IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", chunk => data += chunk);
    req.on("end", () => resolve(data));
    req.on("error", reject);
  });
}

function deleteAccount(channelId?: string): void {
  try {
    if (channelId) {
      const f = join(ACCOUNTS_DIR, `${channelId}.json`);
      if (existsSync(f)) unlinkSync(f);
    } else {
      const files = readdirSync(ACCOUNTS_DIR).filter((f) => f.endsWith(".json"));
      for (const f of files) unlinkSync(join(ACCOUNTS_DIR, f));
    }
    logger.info("Account(s) cleared", { channelId });
  } catch {}
}

async function cacheQrImage(qrcodeId: string, qrcodeUrl: string): Promise<void> {
  const pngBuffer = await generateQrPng(qrcodeUrl);
  qrImageCache.set(qrcodeId, pngBuffer);
}

export function startApiServer(d: ApiServerDeps, port = API_PORT): void {
  deps = d;

  const server = createServer(async (req, res) => {
    const { pathname, search } = parseUrl(req);

    try {
      if (req.method === "OPTIONS") {
        res.writeHead(204, {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
          "Access-Control-Allow-Headers": "Content-Type",
        });
        res.end();
        return;
      }

      // --- CLI notify endpoint (called by cli_service) ---
      if (pathname === "/api/internal/cli-notify" && req.method === "POST") {
        const body = await readBody(req);
        const payload = JSON.parse(body) as NotifyPayload;
        await deliverNotify(payload);
        sendJson(res, { ok: true });
      }

      // --- Quote auto-off (called by cli_service when /top N>10) ---
      else if (pathname === "/api/internal/quote-off" && req.method === "POST") {
        const body = await readBody(req);
        const { user_id } = JSON.parse(body) as { user_id: string };
        if (user_id) disableQuoteFor(user_id);
        sendJson(res, { ok: true });
      }

      // --- Status ---
      else if (pathname === "/api/wechat/status" && req.method === "GET") {
        const channels = deps ? deps.listChannels() : [];
        const accounts: any[] = [];
        try {
          const files = readdirSync(ACCOUNTS_DIR).filter((f) => f.endsWith(".json"));
          for (const f of files) {
            try {
              const data = JSON.parse(readFileSync(join(ACCOUNTS_DIR, f), "utf-8"));
              accounts.push({ accountId: data.accountId, createdAt: data.createdAt });
            } catch {}
          }
        } catch {}

        let daemonRunning = false;
        if (existsSync(PID_FILE)) {
          const pid = parseInt(readFileSync(PID_FILE, "utf-8").trim(), 10);
          if (pid && !isNaN(pid)) {
            try { process.kill(pid, 0); daemonRunning = true; } catch {}
          }
        }
        sendJson(res, { daemonRunning, channels, accounts });
      }

      // --- Reconnect default channel ---
      else if (pathname === "/api/wechat/reconnect" && req.method === "POST") {
        if (!deps) { sendJson(res, { error: "Server not initialized" }, 500); return; }
        deps.stopMonitor();
        deleteAccount();
        logger.info("Reconnect initiated");

        const { qrcodeUrl, qrcodeId } = await startQrLogin();
        await cacheQrImage(qrcodeId, qrcodeUrl);

        logger.info("QR code generated for reconnect", { qrcodeId });
        sendJson(res, { qrcodeId, qrcodeImageUrl: `/api/wechat/qr/image?qrcodeId=${qrcodeId}` });
      }

      // --- Add new user channel ---
      else if (pathname === "/api/wechat/add" && req.method === "POST") {
        if (!deps) { sendJson(res, { error: "Server not initialized" }, 500); return; }
        logger.info("Add new user channel");

        const { qrcodeUrl, qrcodeId } = await startQrLogin();
        await cacheQrImage(qrcodeId, qrcodeUrl);

        logger.info("QR code generated for new channel", { qrcodeId });
        sendJson(res, { qrcodeId, qrcodeImageUrl: `/api/wechat/qr/image?qrcodeId=${qrcodeId}` });
      }

      // --- Serve QR image (proxied to avoid SSL in Python) ---
      else if (pathname === "/api/wechat/qr/image" && req.method === "GET") {
        const qrcodeId = search.get("qrcodeId");
        if (!qrcodeId) { sendJson(res, { error: "qrcodeId required" }, 400); return; }

        const cached = qrImageCache.get(qrcodeId);
        if (!cached) { sendJson(res, { error: "QR image not found" }, 404); return; }

        res.writeHead(200, {
          "Content-Type": "image/png",
          "Content-Length": cached.length,
          "Access-Control-Allow-Origin": "*",
          "Cache-Control": "no-cache",
        });
        res.end(cached);
      }

      // --- Poll QR scan status ---
      else if (pathname === "/api/wechat/qr/status" && req.method === "GET") {
        const qrcodeId = search.get("qrcodeId");
        if (!qrcodeId) { sendJson(res, { error: "qrcodeId required" }, 400); return; }
        const result = await checkQrStatus(qrcodeId);
        if (result.status === "confirmed" && deps) {
          logger.info("QR confirmed, starting monitor");
          deps.startMonitor().catch((err) => {
            logger.error("Failed to start monitor", { error: err instanceof Error ? err.message : String(err) });
          });
        }
        sendJson(res, result);
      }

      // --- List channels ---
      else if (pathname === "/api/wechat/channels" && req.method === "GET") {
        const channels = deps ? deps.listChannels() : [];
        sendJson(res, { channels });
      }

      // --- Remove a channel ---
      else if (pathname === "/api/wechat/channels" && req.method === "DELETE") {
        const channelId = search.get("channelId");
        if (!channelId) { sendJson(res, { error: "channelId required" }, 400); return; }
        if (deps) {
          deps.stopMonitor(channelId);
          deps.removeChannel(channelId);
        }
        deleteAccount(channelId);
        sendJson(res, { ok: true });
      }

      else {
        sendJson(res, { error: "Not found" }, 404);
      }
    } catch (err: any) {
      logger.error("API error", { error: err.message, url: req.url });
      sendJson(res, { error: err.message }, 500);
    }
  });

  server.listen(port, () => {
    logger.info("API server started", { port });
    console.log(`API 服务已启动: http://localhost:${port}`);
  });
}
