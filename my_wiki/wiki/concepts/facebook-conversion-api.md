---
type: concept
title: [Facebook Conversion API (CAPI)](/wiki/concept/Conversions API (CAPI).md)
created: 2026-07-09
updated: 2026-07-09
tags: [data-tracking, technical-infrastructure, facebook-ads, capi]
related: [facebook-pixel, signal-accumulation, [ad-attribution-analysis-sop](/wiki/concept/ad-attribution-analysis-sop.md), utm-parameter-system]
sources: ["7646735167252799098_原文.md"]
---

# Facebook Conversion API (CAPI)

**Facebook Conversion API (CAPI)** 是 Meta 提供的一种服务器对服务器（Server-to-Server）的数据传输协议，用于弥补浏览器端 Pixel 追踪的数据丢失问题。在 2026 年的广告投放环境中，CAPI 已成为确保算法获得完整学习样本的基础设施。

## 核心原理
传统的 [Facebook Pixel](/wiki/concept/[Facebook Pixel](/wiki/concept/facebook-pixel.md).md) 依赖浏览器端代码执行，受限于 iOS 隐私政策更新、广告拦截插件及浏览器 Cookie 限制，通常只能捕获 **40%-70%** 的实际转化数据。这意味着有 30%-60% 的转化行为对算法是“不可见”的，导致模型训练偏差和投放效率下降。

CAPI 允许广告主直接从服务器（如独立站后端、CRM 系统或第三方 SaaS 平台）将用户行为事件（如购买、加购、注册）加密发送给 Facebook 服务器，绕过了浏览器端的限制。

## 为什么 2026 年必须配置 CAPI？
1.  **数据完整性**：结合 Pixel 与 CAPI 的双重追踪，可将数据匹配率提升至 90% 以上，确保算法看到真实的转化全貌。
2.  **降低 CPA**：完整的数据信号能帮助算法更准确地寻找高意向人群，从而降低单次转化成本。
3.  **归因准确性**：解决跨设备、跨浏览器的归因断裂问题，特别是在移动端流量占主导的场景下。

## 实施策略
*   **并行运行**：CAPI 不应完全替代 Pixel，而应与 Pixel 并行运行。Facebook 会自动进行事件去重（Event Deduplication），优先使用质量更高的信号源。
*   **技术门槛**：对于有开发团队的卖家，可直接通过 API 对接；对于中小卖家，可利用 Shopify、WooCommerce 等平台的官方插件或第三方工具（如 Zapier, Stape）实现低代码配置。
*   **关键事件**：优先回传高价值事件（如 Purchase, Lead），确保算法在优化转化目标时有足够的高质量样本。

## 相关概念
*   facebook-pixel：基础的浏览器端追踪工具，需与 CAPI 配合使用。
*   [signal-accumulation](/wiki/concept/[signal-accumulation](/wiki/concept/signal-accumulation.md).md)：CAPI 是加速信号积累、帮助账户快速度过学习期的关键技术手段。
*   [ad-attribution-analysis-sop](/wiki/methodology/ad-attribution-analysis-sop.md)：在归因分析中，CAPI 数据能提供更完整的漏斗视图。
