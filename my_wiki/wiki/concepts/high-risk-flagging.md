---
type: concept
title: "高风险判定"
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, 风控，算法机制，广告运营]
related: [facebook-ad-account-warm-up, signal-accumulation]
sources: ["7563236456279657787_原文.md"]
---

# 高风险判定

**高风险判定**（High-Risk Flagging）是 [Facebook](/wiki/concept/Facebook 广告管理工具.md) 广告系统中针对新账户或异常行为的一种风控机制。当系统检测到广告账户缺乏历史信用记录，却直接尝试执行高价值动作（如直接投放[转化](/wiki/concept/Conversions API (CAPI).md)广告）时，会自动将该账户标记为“高风险”。

## 触发条件
*   **主体特征**：新开设的广告账户，无任何历史消费记录。
*   **行为特征**：在账户生命周期初期，直接选择“转化”（Conversion）作为广告优化目标。
*   **逻辑推演**：系统认为正常的商业行为通常遵循从建立存在感到追求转化的过程。跳过“建立信任”阶段直接追求结果，符合欺诈或低质量投放的特征模式。

## 后果表现
*   **流量限制**：广告虽然显示“活跃”状态，但实际上无法获得展示机会。
*   **不消耗**：广告预算无法被花出，导致营销计划停滞。
*   **审核加剧**：可能面临更频繁或更严格的人工/自动审核。

## 解决方案
避免触发高风险判定的主要方法是实施 [Facebook 广告账户预热](/wiki/concept/facebook-ad-account-warm-up.md) 策略：
1.  先通过互动类广告积累 [信号积累](/wiki/concept/signal-accumulation.md)（点赞、评论、分享）。
2.  待系统信任度提升（通常以消耗一定比例预算为标志）后，再切换至转化目标。

## 相关概念
*   Facebook 广告账户预热
*   信号积累
*   广告系统/平台算法
