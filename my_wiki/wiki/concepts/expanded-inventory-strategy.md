---
type: concept
title: 扩展库存策略
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, strategy, inventory, traffic-expansion]
related: [manual-placement-strategy, ad-immunity-phenomenon, facebook-ads-manager, broad-targeting]
sources: ["7598120794800216433_原文.md"]
---

# 扩展库存策略

**扩展库存策略 (Expanded Inventory Strategy)** 是指在 Facebook 广告投放中，主动开启“扩展库存”选项，以突破常规保守流量池的限制，触达更广泛、更新颖用户群体的进阶优化方法。

## 核心定义
在 Facebook 广告组层级的版位设置中，存在一个常被忽略的“隐藏设置”。默认情况下，系统倾向于将广告投放到“其他库存”（Standard/Other Inventory），即那些环境保守、竞争激烈的成熟位置。**扩展库存**则允许算法将广告分发至更边缘、更新兴或尚未被过度开发的流量场景，特别是那些用户对传统广告形式尚未产生疲劳感的区域。

## 运作机制
该策略主要基于以下逻辑解决流量瓶颈问题：
1.  **规避红海竞争**：常规库存由于大量广告主集中投放，导致竞价激烈，CPM（千次展示成本）居高不下。
2.  **打破广告免疫**：长期暴露在相同广告环境下的用户会产生 [广告免疫现象](/wiki/concept/ad-immunity-phenomenon.md)，对标准形式的广告视而不见。扩展库存能触达那些处于不同内容消费场景、对广告仍保持新鲜感的用户。
3.  **挖掘长尾流量**：通过扩大版位范围，捕捉那些在默认设置下无法覆盖的潜在转化机会。

## 操作路径
1.  进入 [Facebook 广告管理工具](/wiki/entity/facebook-ads-manager.md)。
2.  编辑目标 **广告组 (Ad Set)**。
3.  滚动至 **版位 (Placements)** 模块。
4.  点击 **显示更多设置 (Show More Settings)**。
5.  在 **内容中广告 (In-Stream Ads)** 或相关高级选项中，找到库存类型选择。
6.  从默认的“其他库存”切换为 **“扩展库存”**。

## 适用场景与边界
*   **最佳时机**：
    *   当账户在常规版位上遭遇明显的 **流量枯竭** 或 **成本飙升** 时。
    *   当主要受众群体表现出严重的 **广告疲劳**（频率过高，CTR 下降）时。
    *   作为成熟账户寻求 **第二增长曲线** 的测试手段。
*   **慎用场景**：
    *   **冷启动阶段**：新账户应优先保证流量的精准度，建议使用 [手动版位策略](/wiki/concept/manual-placement-strategy.md) 剔除低质流量，而非盲目扩张。
    *   **极度垂直的 B2B 业务**：若目标受众极其狭窄，过度扩展库存可能导致大量无效曝光，浪费预算。

## 与[手动版位策略](/wiki/concept/manual-placement-strategy.md)的关系
[Facebook 手动版位策略](/wiki/concept/manual-placement-strategy.md) 强调“做减法”，通过关闭低质版位（如 Audience Network）来保护小预算；而 **扩展库存策略** 强调“做加法”，在常规流量跑不动时主动寻找新量。两者并非矛盾，而是针对不同生命周期阶段的互补战术：**先收敛保精准，后扩张求规模**。

## 风险提示
开启扩展库存后，流量的广度增加可能会牺牲一定的精准度。务必密切监控 **转化率 (CVR)** 和 **单次转化成本 (CPA)**。如果发现流量虽大但转化极差，应及时关闭该选项或配合更严格的受众定向使用。