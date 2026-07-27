---
type: concept
title: 通投策略 (Broad Targeting)
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, targeting, algorithm, advanced]
related: [signal-accumulation, facebook-1-3-structure-strategy, algorithmic-model-dependency]
sources: ["7597378294170752881_原文.md"]
---

# 通投策略 (Broad Targeting)

## 定义
**通投策略** (Broad Targeting) 是一种在 Facebook 广告中极度简化定向设置的投放方法。在该策略下，广告主**仅限定目标国家和语言**，而完全放开年龄、性别、兴趣、行为等所有细项定向参数，将受众筛选的工作完全交给 Facebook 的算法模型。

## 核心逻辑：[算法模型依赖](/wiki/concept/algorithmic-model-dependency.md)
通投并非“盲目投放”，其生效高度依赖于**[算法模型依赖](/wiki/concept/algorithmic-model-dependency.md) (Algorithmic Model Dependency)**：
*   **前置条件**：账户必须已经通过其他定向方式（如兴趣叠加、相似受众）积累了足够的**转化数据**（通常建议过去 7 天内有 50+ 转化事件）。
*   **运作机制**：基于 [信号积累](/wiki/concept/signal-accumulation.md)，Facebook 算法利用已建立的转化模型，分析已转化用户的特征（隐性特征），然后在广泛的受众池中自动寻找具有相似特征的新用户。
*   **创意即定向**：在通投模式下，**广告素材**（图片、视频、文案）成为筛选受众的核心工具。只有对内容感兴趣的用户才会点击，从而反向训练算法。

## 战略价值
1.  **突破定向天花板**：人工定向往往受限于广告主的认知偏差，容易遗漏潜在的高价值人群。通投能让算法发现人类无法预设的“隐形受众”。
2.  **规模化放量**：由于受众池极大，通投组是账户在成熟期实现预算大规模扩张（Scaling）而不导致成本急剧上升的关键手段。
3.  **降低维护成本**：无需频繁更新兴趣词或重新制作相似受众，减少了运营的人工干预。

## 风险与禁忌
*   **冷启动禁区**：对于**零数据的新账户**，直接使用通投会导致算法缺乏学习样本，流量泛而不精，造成严重的预算浪费。**必须先有数据，后有通投。**
*   **素材要求高**：如果素材缺乏针对性或吸引力，通投会迅速吸引大量低质点击（如误触、非目标人群），导致转化率崩盘。

## 在“一三结构”中的角色
在 [Facebook 广告“一三结构”稳定打法](/wiki/methodology/facebook-1-3-structure-strategy.md) 中，通投组被设定为**第三组**，专门负责“放量拉新”。它建立在第一组（兴趣叠加）和第二组（相似受众合并）所积累的数据模型基础之上，形成“人工筛选 -> 模型复用 -> 算法探索”的完整闭环。

## 相关链接
*   [信号积累](/wiki/concept/signal-accumulation.md)
*   [Facebook 广告“一三结构”稳定打法](/wiki/methodology/facebook-1-3-structure-strategy.md)
*   算法模型依赖 (注：此处指代一种状态描述，具体逻辑见正文)
