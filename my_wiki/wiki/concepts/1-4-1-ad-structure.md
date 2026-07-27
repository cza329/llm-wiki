---
type: concept
title: "[1:4:1 广告结构](/wiki/concept/1:4:1 广告结构.md)"
created: 2026-07-09
updated: 2026-07-09
tags: [ad-structure, audience-testing, abo]
related: [facebook-three-stage-testing-methodology, single-variable-principle-in-ads, abo]
sources: ["7651624657951815281_原文.md"]
---

# 1:4:1 广告结构

**1:4:1 广告结构**是 Facebook 广告测试中专用于 **“测人群”** 阶段的账户搭建模型。其核心目的是在固定“赢家素材”的前提下，验证不同受众定向对转化效果的影响。

## 结构定义
*   **1 个广告系列 (Campaign)**：统一营销目标。
*   **4 个广告组 (Ad Sets)**：每个广告组设置不同的受众定向（如不同的兴趣词、行为标签或类似受众）。
*   **1 个通用素材 (Ad)**：所有广告组均使用同一条在第一阶段测试中胜出的“赢家素材”。

## 适用场景
*   **测试阶段中期**：当已经拥有经过验证的高 CTR、低 CPC 素材，需要寻找对该素材反应最强烈的特定人群时。
*   **[ABO](/wiki/concept/[ABO](/wiki/concept/ABO 与 CBO 预算策略分工.md) 与 CBO 预算策略分工.md) 模式**：必须配合 **ABO** 使用，以确保每个受众组都能获得独立的预算进行测试，防止系统自动将预算倾斜给容易转化的组而忽略其他组的测试机会。

## 操作逻辑
1.  **固定变量**：所有广告组必须使用完全相同的素材、落地页和出价策略。
2.  **唯一变量**：仅改变广告组的受众设置（例如：组 1 测“健身兴趣”，组 2 测“瑜伽兴趣”，组 3 测“健康饮食兴趣”等）。
3.  **数据评估**：重点关注 **加购成本**、**发起结账次数** 及 **ROAS**。数据最好的广告组对应的受众即为“赢家受众”。

## 核心原则
*   **[单一变量原则](/wiki/concept/[单一变量原则](/wiki/concept/单一变量原则.md).md)**：严格遵守 [单一变量原则](/wiki/concept/single-variable-principle-in-ads.md)，确保数据差异仅由受众不同引起。
*   **赢家素材前置**：严禁在未确定素材优劣前使用此结构，否则无法判断数据好坏是源于素材差还是人群不准。

## 关联概念
*   此结构是 [Facebook 广告三阶段测试法](/wiki/concept/facebook-three-stage-testing-methodology.md) 的第二步。
*   是对 [单一变量原则](/wiki/concept/single-variable-principle-in-ads.md) 的具体架构落地。