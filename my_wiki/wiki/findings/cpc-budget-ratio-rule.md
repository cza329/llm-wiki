---
type: finding
title: "预算 - 点击成本倍数法则"
created: 2026-07-07
updated: 2026-07-07
tags: [google-ads, budget-rule, cpc, heuristic]
related: [google-ads-non-spend-causes, google-ads-ad-scheduling]
sources: ["7573998213536277945_原文.md"]
---

# 预算 - 点击成本倍数法则

**预算 - 点击成本倍数法则**是 [Google Ads](/wiki/concept/google-ads.md) 投放中用于确定最低有效日预算的启发式规则。该规则指出，为了确保广告系统能够正常参与竞价并获得基础展示量，**每日预算应至少设置为[平均点击成本（CPC）](/wiki/concept/cpc.md)的 3 到 5 倍**。

## 规则详解

### 计算公式
$$ \text{最低日预算} = \text{平均 CPC} \times [3, 5] $$

### 逻辑依据
*   **竞价频次需求**：广告系统需要一定的尝试次数来探索高转化潜力的流量。如果预算仅够支付 1-2 次点击，系统将无法完成基本的统计学习，导致广告展示极度不稳定甚至完全停止。
*   **波动缓冲**：实际 CPC 会随竞争环境波动。预留 3-5 倍的空间可以防止因单次点击成本临时上涨而导致预算瞬间耗尽，从而错过后续的高价值展示机会。

### 应用实例
假设某 B2B 行业的核心关键词平均 CPC 为 **$5.00**：
*   **错误设置**：日预算 $10.00（仅够 2 次点击）。结果：广告极少展示，长期不消耗。
*   **合规设置**：日预算 $15.00 - $25.00（够 3-5 次点击）。结果：系统有足够空间参与竞价，广告开始正常消耗并积累数据。

## 适用范围与局限
*   **适用场景**：主要用于 **[Google Ads](/wiki/concept/google-ads.md) 搜索广告** 的冷启动阶段，特别是针对新手账户或新建立的广告系列。
*   **与小预算排期的关系**：此规则是 [google-ads-ad-scheduling](/wiki/concept/[google-ads-ad-scheduling](/wiki/concept/google-ads-ad-scheduling.md).md) 的前置条件。如果总预算连最低倍数要求都无法满足，单纯依靠“分时段投放”可能依然无法触发展示，因为分时段进一步压缩了可用预算的时间窗口。
*   **特殊行业调整**：对于超高 CPC 行业（如某些法律服务 CPC 可达$50+），新手可能难以承担$150+的日预算。此时应考虑长尾关键词策略以降低平均 CPC，而非强行降低预算倍数。

## 相关发现
*   [keyword-search-volume-threshold](/wiki/finding/[keyword-search-volume-threshold](/wiki/concept/[keyword-search-volume-threshold](/wiki/concept/keyword-search-volume-threshold.md).md).md)：配合本规则，确保“有钱花”且“有地花”。
*   [google-ads-non-spend-causes](/wiki/concept/[google-ads-non-spend-causes](/wiki/concept/google-ads-non-spend-causes.md).md)：本规则是解决不消耗问题的核心手段之一。
