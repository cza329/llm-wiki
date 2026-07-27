---
type: entity
title: Conversions API (CAPI)
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, tracking, api, technical-infrastructure]
related: [data-integrity-strategy, utm-parameter-system, granular-attribution]
sources: ["7646735167252799098_原文.md"]
---

# Conversions API (CAPI)

**Conversions API (CAPI)** 是 Meta (Facebook) 提供的一种数据连接工具，允许广告主通过服务器对服务器 (Server-to-Server) 的方式，直接将网站、APP 或线下系统中的转化数据发送给 Meta。它是解决浏览器端数据丢失、提升广告归因准确性的关键技术基础设施。

## 核心功能

- **数据补全**：在 iOS 隐私政策 (ATT) 和浏览器限制 (如 ITP) 导致 Pixel 数据大量丢失（仅能捕捉 40%-70%）的背景下，CAPI 能够捕获那些 Pixel 无法追踪的转化事件，显著完善数据视图。
- **事件匹配**：通过传递用户邮箱、电话、IP 地址等哈希值，CAPI 能将线下或服务器端的事件与 Facebook 用户账号进行高精度匹配。
- **去重处理**：当 Pixel 和 CAPI 同时发送同一事件时，Meta 系统会自动识别并去重，确保转化数据不被重复计算。

## 与 Pixel 的区别

| 特性 | Facebook Pixel | Conversions API (CAPI) |
| :--- | :--- | :--- |
| **数据传输方式** | 浏览器端 (Browser-to-Server) | 服务器端 (Server-to-Server) |
| **受隐私政策影响** | 高 (易被拦截、屏蔽) | 低 (直接传输，更稳定) |
| **数据完整性** | 部分 (约 40%-70%) | 高 (可补全剩余缺失数据) |
| **实施难度** | 低 (代码片段植入) | 中/高 (需服务器配置或插件支持) |
| **实时性** | 高 | 高 |

## 部署方式

1.  **合作伙伴集成**：通过 Shopify、WordPress (WooCommerce)、Google Tag Manager 等主流平台的官方插件一键开启，适合中小卖家。
2.  **API 直接开发**：通过 Meta Marketing API 自行编写代码对接，适合有技术开发能力的大型企业或定制系统。
3.  **第三方工具**：使用 Stape、Zapier 等中间件服务进行配置。

## 战略价值

在 2026 年的投放环境中，CAPI 已不再是“可选项”，而是**必选项**。
- **赋能 AI**：完整的数据回传是 Facebook AI 算法（如 Advantage+）高效运行的燃料。没有 CAPI，算法如同“半盲”，难以在宽泛定向中找到精准人群。
- **降低成本**：更准确的数据意味着更精准的归因，有助于系统优化出价，降低 CPA，提升 ROAS。
- **受众构建**：基于 CAPI 回传的完整转化数据创建的类似受众 (Lookalike Audiences)，其质量远高于仅基于 Pixel 数据的受众。

## 关联实体
- [Facebook 广告管理工具](/wiki/entity/facebook-ads-manager.md)
- [Semrush](/wiki/entity/semrush.md) (用于分析自然流量与付费流量的协同)