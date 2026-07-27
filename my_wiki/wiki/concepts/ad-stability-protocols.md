---
type: concept
title: 广告稳定性协议
created: 2026-07-07
updated: 2026-07-07
tags: [facebook-ads, crisis-management, optimization-rules]
related: [micro-geo-targeting-strategy, flexible-creative-optimization, facebook-ads-manager]
sources: ["7591423023647900529_原文.md"]
---

# 广告稳定性协议 (Ad Stability Protocols)

**广告稳定性协议**是一套针对 Facebook 广告账户出现“大批掉量”、“成本飙升”或“投放不稳定”等危机情境下的防御性操作准则。其核心理念是在算法波动期，优先保障**数据密度**与**系统学习效率**，而非追求极致的定向精准度。

## 核心原则：两不碰
在账户不稳定期间，严禁执行以下两类激进操作：

### 1. 不碰单一素材
*   **原理**：当前算法重点抓取素材特征，单一素材无法提供足够的优化维度。
*   **对策**：必须启用 [灵活广告素材](/wiki/concept/flexible-creative-optimization.md)，通过多素材组合为系统提供丰富的探索空间。

### 2. 不碰细碎地理定向
*   **原理**：基于**地理粒度与学习成本悖论**。将定向拆分过细（如城市级、邮编级）会迫使系统建立多个独立的学习集，导致预算分散、学习周期拉长且效果不可控。
*   **对策**：回退至**国家层级定向**（如直接投全美），聚合流量池，降低系统学习门槛，以换取投放的稳定性。

## 适用边界
本协议主要适用于**危机干预场景**。对于高客单价产品在账户极度稳定时期的精细化运营，仍可参考 [微观地理定位策略](/wiki/concept/micro-geo-targeting-strategy.md)，但需时刻监控成本波动，一旦触发不稳定阈值，应立即执行本协议中的“回退”操作。
