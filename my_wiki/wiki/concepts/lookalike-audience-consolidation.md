---
type: concept
title: 相似受众合并策略
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, audience, optimization, lookalike]
related: [detailed-targeting, facebook-1-3-structure-strategy, budget-efficiency-optimization]
sources: ["7597378294170752881_原文.md"]
---

# 相似受众合并策略

## 定义
**相似受众合并策略** (Lookalike Audience Consolidation) 是指在 [Facebook](/wiki/concept/facebook-ads-manager.md) 广告投放中，将多个不同来源（如购买、加购、发起结账）或不同比例（1%、3%、5%）的[相似受众包](/wiki/concept/lookalike-audiences.md)（Lookalike Audiences），**集中投放于同一个广告组内**，而非为每个受众包单独创建广告组的优化战术。

## 核心原理
该策略旨在解决多广告组并行投放相似受众时产生的**[内部竞争](/wiki/concept/internal-competition.md) (Internal Competition)** 问题。
1.  **避免自我竞价**：当多个广告组 targeting 重叠度较高的相似受众时，它们会在同一广告拍卖中相互竞争，导致广告主自己抬高 [CPM](/wiki/concept/cpm.md)（千次展示费用）和 [CPA](/wiki/concept/cpa.md)（单次行动成本）。
2.  **扩大算法空间**：合并后的受众池容量更大，给予 [Facebook](/wiki/concept/facebook-ads-manager.md) 算法更多的探索自由度。算法可以在统一的池子中动态分配预算给表现最好的细分人群，而不是被人为割裂在多个小池中受限。
3.  **提升稳定性**：单一的大受众组比多个小受众组更能抵抗数据波动，减少因某个小受众组数据稀疏而导致的学习失败。

## 操作指南
*   **传统做法（不推荐）**：为"1% 购买相似受众”、“3% 购买相似受众”、“1% 加购相似受众”分别建立独立的广告组。
*   **合并做法（推荐）**：
    1.  在广告组层级的“受众”设置中。
    2.  同时添加所有相关的[相似受众包](/wiki/concept/lookalike-audiences.md)。
    3.  确保这些受众属于同一个广告系列下的**唯一**广告组。
    4.  配合 [Facebook 广告“一三结构”稳定打法](/wiki/methodology/facebook-1-3-structure-strategy.md) 使用，作为其中的第二组。

## 适用场景
*   **成熟账户**：拥有多个高质量的数据源（[像素事件](/wiki/concept/pixel-events.md)）。
*   **预算有限**：需要避免因[内部竞争](/wiki/concept/internal-competition.md)导致的预算浪费。
*   **追求稳定**：希望减少账户波动，获得更平滑的成本曲线。

## 注意事项
*   合并并不意味着放弃测试。如果需要测试不同素材对特定相似受众的效果，应在**广告层级**进行区分，或在不同的广告系列中进行 A/B 测试，而不是在受众层级过度细分。
*   此策略依赖于 Facebook 算法的智能分发能力，因此在账户完全没有转化数据（冷启动极早期）时，可能仍需先通过[兴趣定向](/wiki/concept/interest-targeting.md)或单一高质相似受众建立初步模型。

## 相关链接
*   [细分定位](/wiki/concept/detailed-targeting.md)
*   [Facebook 广告“一三结构”稳定打法](/wiki/methodology/facebook-1-3-structure-strategy.md)
*   [预算效率优化](/wiki/concept/budget-efficiency-optimization.md)
