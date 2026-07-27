---
type: concept
title: 渐进式扩量 (Gradual Scaling)
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, scaling, budget-management, algorithm-stability]
related: [budget-signal-acceleration, learning-phase-protection, ad-stability-protocols]
sources: ["7646735167252799098_原文.md"]
---

# 渐进式扩量 (Gradual Scaling)

**渐进式扩量** 是指在 [Facebook](/wiki/concept/[Facebook](/wiki/concept/Facebook 广告管理工具.md) 广告管理工具.md) 广告表现稳定后，通过小幅度、分批次增加预算的方式，引导算法平稳扩大投放规模，避免因预算剧烈波动导致模型跑偏或性能下降的策略。

## 核心逻辑

Facebook 的 AI 算法是基于历史数据建立预测模型的。当预算发生突变时，系统原有的模型可能无法适应新的资金量级，导致其重新进入不稳定的探索状态，甚至将广告投送给不相关的人群，造成 CPA 飙升。

## 操作法则

- **增幅限制**：对表现良好的广告组，每次预算增加幅度控制在 **20%-30%** 之间。
- **时间间隔**：两次调整之间至少间隔 **3-5 天**。
- **目的**：给算法足够的时间去消化新增的预算，并在原有成功模型的基础上逐步探索新的增量人群，确保 ROAS 的稳定性。

## 常见误区

- **暴力扩量**：一次性将预算翻倍或增加数倍。这种做法极易破坏已建立的学习模型，导致广告组“猝死”或成本失控。
- **频繁调整**：每天甚至每小时都在调整预算。这会不断打断算法的学习节奏，使其永远处于动荡之中，无法进入稳定产出期。

## 适用场景

- **成熟广告组**：适用于已经度过学习期、连续多天保持稳定转化和理想 ROAS 的广告组。
- **不适用场景**：对于尚在学习期内或数据波动极大的广告组，应优先保持稳定或进行素材优化，而非急于扩量。

## 关联概念
- [预算信号加速](/wiki/concept/budget-signal-acceleration.md) (注：[预算信号加速](/wiki/concept/budget-signal-acceleration.md)通常指在确认素材极强时的激进策略，而渐进式扩量是常规稳健策略，两者需根据账户风险承受能力选择)
- [学习期保护机制](/wiki/concept/learning-phase-protection.md)
- [广告稳定性协议](/wiki/concept/ad-stability-protocols.md)