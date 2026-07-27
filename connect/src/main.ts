import process from 'node:process';
import { spawnSync } from 'node:child_process';
import { join, basename } from 'node:path';
import { unlinkSync, writeFileSync, mkdirSync, readFileSync, existsSync, readdirSync } from 'node:fs';

import { WeChatApi } from './wechat/api.js';
import { loadLatestAccount, loadAllAccounts, type AccountData } from './wechat/accounts.js';
import { startQrLogin, waitForQrScan } from './wechat/login.js';
import { createMonitor, type MonitorCallbacks } from './wechat/monitor.js';
import { createSender } from './wechat/send.js';
import { downloadImage, extractText, extractFirstImageUrl, extractFirstFileItem, downloadFile } from './wechat/media.js';
import { loadConfig, saveConfig } from './config.js';
import { chat } from './glm.js';
import { startApiServer, type ApiServerDeps } from './api.js';
import { logger } from './logger.js';
import { DATA_DIR } from './constants.js';
import { fileProcessor } from './file-processor.js';
import { MessageType, type WeixinMessage } from './wechat/types.js';
import { tryParseCommand, randomEaster } from './cli/router.js';
import { registerUserChannel } from './cli/notify.js';
import { dispatchCommand, fetchUserTasks, getCliApiBase } from './cli/client.js';
import { toggleQuote as toggleQuoteLocal } from './cli/settings.js';
import { API_PORT } from './api.js';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface WechatContext {
  sendText(text: string): Promise<void>;
  sendFile(filePath: string): Promise<void>;
  startTyping(): () => void;
  raw: WeixinMessage;
  text: string;
  imagePath: string | null;
  filePath: string | null;
}

export type MessageHandler = (ctx: WechatContext) => Promise<void>;

// ---------------------------------------------------------------------------
// Setup — QR code login (CLI)
// ---------------------------------------------------------------------------

async function runSetup(): Promise<void> {
  mkdirSync(DATA_DIR, { recursive: true });
  const QR_PATH = join(DATA_DIR, 'qrcode.png');
  console.log('正在设置...\n');

  while (true) {
    const { qrcodeUrl, qrcodeId } = await startQrLogin();
    const isHeadlessLinux = process.platform === 'linux' && !process.env.DISPLAY && !process.env.WAYLAND_DISPLAY;

    if (isHeadlessLinux) {
      try {
        const qrcodeTerminal = await import('qrcode-terminal');
        console.log('请用微信扫描下方二维码：\n');
        qrcodeTerminal.default.generate(qrcodeUrl, { small: true });
        console.log(); console.log('二维码链接：', qrcodeUrl); console.log();
      } catch {
        console.log('无法在终端显示二维码，请访问链接：'); console.log(qrcodeUrl); console.log();
      }
    } else {
      const QRCode = await import('qrcode');
      const pngData = await QRCode.toBuffer(qrcodeUrl, { type: 'png', width: 400, margin: 2 });
      writeFileSync(QR_PATH, pngData);
      const platform = process.platform;
      const cmd = platform === 'darwin' ? 'open' : platform === 'win32' ? 'cmd' : 'xdg-open';
      const args = platform === 'win32' ? ['/c', 'start', '', QR_PATH] : [QR_PATH];
      spawnSync(cmd, args, { stdio: 'ignore' });
      console.log('已打开二维码图片，请用微信扫描：'); console.log(`图片路径: ${QR_PATH}\n`);
    }
    console.log('等待扫码绑定...');
    try { await waitForQrScan(qrcodeId); console.log('绑定成功!'); break; }
    catch (err: any) { if (err.message?.includes('expired')) { console.log('二维码已过期，正在刷新...\n'); continue; } throw err; }
  }
  try { unlinkSync(QR_PATH); } catch {}
  console.log('运行 npm start 启动服务');
}

// ---------------------------------------------------------------------------
// PID lock
// ---------------------------------------------------------------------------

const PID_FILE = join(DATA_DIR, 'daemon.pid');

function acquirePidLock(): void {
  mkdirSync(DATA_DIR, { recursive: true });
  if (existsSync(PID_FILE)) {
    const oldPid = parseInt(readFileSync(PID_FILE, 'utf-8').trim(), 10);
    if (oldPid && !isNaN(oldPid)) {
      try { process.kill(oldPid, 0); console.error(`守护进程已在运行 (PID: ${oldPid})`); process.exit(1); }
      catch { unlinkSync(PID_FILE); }
    }
  }
  writeFileSync(PID_FILE, String(process.pid), 'utf-8');
}

function releasePidLock(): void {
  try { unlinkSync(PID_FILE); } catch {}
}

// ---------------------------------------------------------------------------
// Multi-channel monitor management
// ---------------------------------------------------------------------------

interface ChannelState {
  accountId: string;
  monitor: ReturnType<typeof createMonitor>;
  histories: Map<string, Array<{ role: 'user' | 'assistant'; content: string }>>;
}

const channels = new Map<string, ChannelState>();

function listChannels(): string[] {
  return Array.from(channels.keys());
}

function stopMonitor(channelId?: string): void {
  if (channelId) {
    const ch = channels.get(channelId);
    if (ch) { ch.monitor.stop(); channels.delete(channelId); logger.info('Channel stopped', { channelId }); }
  } else {
    for (const [id, ch] of channels) { ch.monitor.stop(); }
    channels.clear();
    logger.info('All channels stopped');
  }
}

function removeChannel(channelId: string): void {
  const ch = channels.get(channelId);
  if (ch) { ch.monitor.stop(); channels.delete(channelId); }
}

async function startMonitor(channelId?: string): Promise<void> {
  let account: AccountData | null = null;

  if (channelId) {
    const accounts = loadAllAccounts();
    account = accounts.find(a => a.accountId === channelId) || null;
  } else {
    account = loadLatestAccount();
  }

  if (!account) {
    logger.error('No account found', { channelId });
    return;
  }

  // Already running? Skip
  if (channels.has(account.accountId)) {
    logger.info('Channel already running', { accountId: account.accountId });
    return;
  }

  const api = new WeChatApi(account.botToken, account.baseUrl);
  const sender = createSender(api, account.accountId);
  const sharedCtx = { lastContextToken: '' };
  const messageQueue: WeixinMessage[] = [];
  let processingQueue = false;
  const histories = new Map<string, Array<{ role: 'user' | 'assistant'; content: string }>>();

  async function drainQueue(): Promise<void> {
    if (processingQueue) return;
    processingQueue = true;
    while (messageQueue.length > 0) {
      const msg = messageQueue.shift()!;
      await handleMessage(msg, account!, sender, sharedCtx, histories);
    }
    processingQueue = false;
  }

  const callbacks: MonitorCallbacks = {
    onMessage: async (msg) => { messageQueue.push(msg); drainQueue(); },
    onSessionExpired: () => { logger.warn('Session expired', { accountId: account!.accountId }); },
  };

  const monitor = createMonitor(api, callbacks);
  channels.set(account.accountId, { accountId: account.accountId, monitor, histories });

  logger.info('Monitor started', { accountId: account.accountId });
  console.log(`微信监听已启动 (账号: ${account.accountId})`);
  monitor.run().catch((err) => {
    logger.error('Monitor crashed', { accountId: account.accountId, error: err instanceof Error ? err.message : String(err) });
    channels.delete(account!.accountId);
  });
}

// ---------------------------------------------------------------------------
// Message handling
// ---------------------------------------------------------------------------

async function handleMessage(
  msg: WeixinMessage,
  account: AccountData,
  sender: ReturnType<typeof createSender>,
  sharedCtx: { lastContextToken: string },
  histories: Map<string, Array<{ role: 'user' | 'assistant'; content: string }>>,
): Promise<void> {
  if (msg.message_type !== MessageType.USER) return;
  if (!msg.from_user_id || !msg.item_list) return;
  if (account.userId && msg.from_user_id !== account.userId) return;

  const contextToken = msg.context_token ?? '';
  const fromUserId = msg.from_user_id;
  sharedCtx.lastContextToken = contextToken;

  const userText = msg.item_list.map((item) => extractText(item)).filter(Boolean).join('\n');
  const imageItem = extractFirstImageUrl(msg.item_list);
  const fileItem = extractFirstFileItem(msg.item_list);

  let imagePath: string | null = null;
  if (imageItem) imagePath = await downloadImage(imageItem);
  let filePath: string | null = null;
  if (fileItem) filePath = await downloadFile(fileItem);

  const ctx: WechatContext = {
    sendText: (text) => sender.sendText(fromUserId, contextToken, text),
    sendFile: (path) => sender.sendFile(fromUserId, contextToken, path),
    startTyping: () => sender.startTyping(fromUserId, contextToken),
    raw: msg, text: userText, imagePath, filePath,
  };

  try {
    // === CLI 命令路由 ===
    if (userText.startsWith("/")) {
      registerUserChannel(fromUserId, contextToken, ctx.sendText);
      const parsed = tryParseCommand(userText);

      if (parsed && parsed.type === "empty") {
        await handleChat(ctx, histories);
        return;
      }
      if (parsed && parsed.type === "unknown") {
        await ctx.sendText(`未知命令: /${parsed.cmd}，发送 /help 查看可用命令`);
        return;
      }
      if (parsed && parsed.type === "easter") {
        await ctx.sendText(randomEaster(parsed.digit));
        return;
      }
      if (parsed && parsed.type === "chain") {
        try {
          if (parsed.commands.length === 1 && parsed.commands[0] === "quote") {
            const r = toggleQuoteLocal(fromUserId);
            await ctx.sendText(r.message);
            return;
          }

          if (parsed.commands.length === 1 && parsed.commands[0] === "status") {
            let tasks: any[];
            try {
              tasks = await fetchUserTasks(fromUserId);
            } catch (err) {
              await ctx.sendText(
                `CLI 服务不可用：${err instanceof Error ? err.message : String(err)}`,
              );
              return;
            }
            const fileStatus = fileProcessor.getStatus();
            const lines: string[] = [];
            if (fileStatus.files.length > 0) {
              lines.push(`文件处理 (${fileStatus.files.length}):`);
              for (const f of fileStatus.files) {
                lines.push(`  [文件:${f.filename}]  ${f.state}`);
              }
            }
            const active = tasks.filter(t => t.status === "queued" || t.status === "running");
            if (active.length > 0) {
              lines.push(`\nCLI 进行中 (${active.length}):`);
              for (const t of active) {
                const stepInfo = t.steps ? `  步骤 ${(t.current_step ?? 0) + 1}/${t.steps.length}` : "";
                lines.push(`  #${t.task_id}  [/${(t.steps || []).join("/")}]  ${t.status}${stepInfo}`);
              }
            }
            const finished = tasks.filter(t => t.status === "completed" || t.status === "failed" || t.status === "timeout");
            if (finished.length > 0) {
              const recent = finished.slice(-5);
              lines.push(`\nCLI 最近完成 (${finished.length}${finished.length > 5 ? "，仅显示最近5条" : ""}):`);
              for (const t of recent) {
                lines.push(`  #${t.task_id}  [/${(t.steps || []).join("/")}]  ${t.status}`);
              }
            }
            if (lines.length === 0) lines.push("无任务。");
            await ctx.sendText(lines.join("\n"));
            return;
          }

          const resp = await dispatchCommand(fromUserId, parsed, {
            apiBase: `http://localhost:${API_PORT}`,
            contextToken,
            fromUserId,
          });

          if (resp.status === "completed" && resp.result) {
            await ctx.sendText(resp.result);
          } else if (resp.status === "queued" && resp.task_id) {
            await ctx.sendText(`任务 #${resp.task_id} 已提交，使用 /status 查看进度`);
          }
          return;
        } catch (err) {
          logger.error("CLI dispatch error", { error: err instanceof Error ? err.message : String(err) });
          await ctx.sendText("CLI 服务不可用，请稍后重试");
          return;
        }
      }
    }
    // === CLI 命令路由结束 ===

    // Image → process through pipeline (no LLM)
    if (ctx.imagePath) {
      const fileName = basename(ctx.imagePath);
      await ctx.sendText(`已收到${fileName}文件，正在处理中`);
      fileProcessor.enqueue({
        filePath: ctx.imagePath,
        filename: fileName,
        sendText: ctx.sendText,
      });
      return;
    }

    // File attachment → process through pipeline (no LLM)
    if (ctx.filePath) {
      const fileName = basename(ctx.filePath);
      await ctx.sendText(`已收到${fileName}文件，正在处理中`);
      fileProcessor.enqueue({
        filePath: ctx.filePath,
        filename: fileName,
        sendText: ctx.sendText,
      });
      return;
    }

    await handleChat(ctx, histories);
  } catch (err) {
    logger.error('Handler error', { error: err instanceof Error ? err.message : String(err) });
    await sender.sendText(fromUserId, contextToken, '处理消息时出错，请稍后重试。');
  }
}

// ---------------------------------------------------------------------------
// Message splitting
// ---------------------------------------------------------------------------

const MAX_MESSAGE_LENGTH = 4000;

function splitMessage(text: string): string[] {
  if (text.length <= MAX_MESSAGE_LENGTH) return [text];
  const blocks = text.split(/\n\n+/).filter(b => b.length > 0);
  const chunks: string[] = [];
  let current = '';
  for (const block of blocks) {
    if (current.length === 0) {
      current = block.length <= MAX_MESSAGE_LENGTH ? block : splitBlock(block);
      if (current.length > MAX_MESSAGE_LENGTH) { chunks.push(current); current = ''; }
    } else if (current.length + 2 + block.length <= MAX_MESSAGE_LENGTH) {
      current += '\n\n' + block;
    } else {
      chunks.push(current);
      current = block.length <= MAX_MESSAGE_LENGTH ? block : '';
      if (block.length > MAX_MESSAGE_LENGTH) { chunks.push(splitBlock(block)); current = ''; }
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

function splitBlock(text: string): string {
  if (text.length <= MAX_MESSAGE_LENGTH) return text;
  const idx = text.lastIndexOf('\n', MAX_MESSAGE_LENGTH);
  return idx >= MAX_MESSAGE_LENGTH * 0.3 ? text.slice(0, idx) : text.slice(0, MAX_MESSAGE_LENGTH);
}

// ---------------------------------------------------------------------------
// Chat handler
// ---------------------------------------------------------------------------

const MAX_HISTORY = 50;

async function handleChat(
  ctx: WechatContext,
  histories: Map<string, Array<{ role: 'user' | 'assistant'; content: string }>>,
): Promise<void> {
  const userId = ctx.raw.from_user_id!;
  if (!histories.has(userId)) histories.set(userId, []);
  const history = histories.get(userId)!;

  const userContent = ctx.text || '';
  if (!userContent) { await ctx.sendText('暂不支持此类型消息，请发送文字。'); return; }

  history.push({ role: 'user', content: userContent });
  while (history.length > MAX_HISTORY) history.shift();

  const stopTyping = ctx.startTyping();
  try {
    const { reply, citedArticles } = await chat(userContent, history.slice(0, -1), userId);
    history.push({ role: 'assistant', content: reply });

    // Fire-and-forget: forward chat turn to Python for per-user MD logging
    const chatLogBase = getCliApiBase();
    void fetch(`${chatLogBase}/api/chat/log`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, user_text: userContent, reply }),
    }).catch(err => {
      logger.warn("chat log forward failed", { error: err instanceof Error ? err.message : String(err) });
    });

    for (const chunk of splitMessage(reply)) await ctx.sendText(chunk);

    if (citedArticles.length > 0) {
      const lines = ['📖 知识库引用页面：'];
      for (const art of citedArticles) {
        const isIndex = /(^|\/)index\.md$/i.test(art.path);
        if (isIndex) {
          lines.push(`\n📄 ${art.title} (${art.path})\n`);
        } else {
          lines.push(`\n📄 ${art.title} (${art.path})\n${art.content.slice(0, 500)}\n`);
        }
      }
      for (const chunk of splitMessage(lines.join('\n'))) await ctx.sendText(chunk);
    }
  } catch (err) {
    logger.error('Chat API error', { error: err instanceof Error ? err.message : String(err) });
    await ctx.sendText('抱歉，处理消息时出错了，请稍后重试。');
  } finally {
    stopTyping();
  }
}

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

export { runSetup as setup };

const command = process.argv[2];

if (command === 'setup') {
  runSetup().catch((err) => {
    logger.error('Setup failed', { error: err instanceof Error ? err.message : String(err) });
    console.error('设置失败:', err);
    process.exit(1);
  });
} else if (command === 'start' || !command) {
  const config = loadConfig();
  logger.info('Chat API URL', { chatApiUrl: config.chatApiUrl });
  saveConfig(config);

  acquirePidLock();

  const apiDeps: ApiServerDeps = {
    stopMonitor,
    startMonitor,
    listChannels,
    removeChannel,
  };

  startApiServer(apiDeps);

  function shutdown(): void {
    logger.info('Shutting down...');
    for (const [, ch] of channels) ch.monitor.stop();
    releasePidLock();
    process.exit(0);
  }
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);

  // Start monitors for all existing accounts
  const allAccounts = loadAllAccounts();
  for (const account of allAccounts) {
    startMonitor(account.accountId).catch((err) => {
      logger.error('Failed to start monitor', { accountId: account.accountId, error: err instanceof Error ? err.message : String(err) });
    });
  }
}
