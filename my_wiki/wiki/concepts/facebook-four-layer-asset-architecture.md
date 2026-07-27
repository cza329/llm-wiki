---
type: concept
title: "Facebook 四层资产架构"
created: 2026-07-09
updated: 2026-07-09
tags: [facebook, architecture, strategy, risk-management]
related: [facebook-page, business-manager, facebook-enterprise-ad-account, facebook-personal-profile, account-dispersion-strategy, facebook-ad-three-tier-structure]
sources: ["7653651689698499697_原文.md"]
---

# Facebook 四层资产架构

**Facebook 四层资产架构** 是指 Facebook 投放体系中，**[个人账号](/wiki/concept/facebook-personal-profile.md)**、**[公共主页](/wiki/concept/facebook-page.md)**、**[Business Manager (BM)](/wiki/concept/business-manager.md)** 和 **[企业广告账户](/wiki/concept/facebook-enterprise-ad-account.md)** 四者之间层层递进、相互依存的逻辑关系。

## 架构层级详解

1.  **第一层：[个人账号](/wiki/concept/facebook-personal-profile.md) (Personal Profile)**
    -   **角色**：体系的“钥匙”与基础入口。
    -   **功能**：用于创建/管理[公共主页](/wiki/concept/facebook-page.md)，操作 BM，默认关联个人广告户。
    -   **注意**：非直接投放核心，重在作为身份凭证。

2.  **第二层：公共主页 (Facebook Page)**
    -   **角色**：**运营核心**与品牌资产主体。
    -   **功能**：对外承接流量，建立信任，完成转化。
    -   **原则**：所有架构设计应围绕保护公共主页展开。

3.  **第三层：[Business Manager (BM)](/wiki/concept/business-manager.md)**
    -   **角色**：管理中枢。
    -   **功能**：集中统一管理主页、像素、WhatsApp 及广告账户，实现权限隔离与团队协作。

4.  **第四层：[企业广告账户](/wiki/concept/facebook-enterprise-ad-account.md) (Business Ad Account)**
    -   **角色**：投放载体。
    -   **功能**：承载具体的广告消耗与投放任务，分为普通户、二不限、三不限等不同等级。

## 核心原则：以公共主页为中心
该架构的核心论点是：**Facebook 真正运营的不是个人账号，而是公共主页**。个人账号仅是入口，BM 是中枢，广告户是载体，一切皆服务于公共主页的发展与安全。

## 与“广告三层级结构”的区别
需注意区分本概念与 [Facebook 广告三层级架构](/wiki/concept/facebook-ad-three-tier-structure.md)：
-   **四层资产架构**：宏观的账户与资产管理体系（人 - 页-BM- 户），关乎风控与资产保全。
-   **广告三层级结构**：微观的广告内部设置（系列-Campaign / 组-Ad Set / 广告-Ad），关乎投放策略与优化。

## 稳定性策略
基于此架构，推荐实施 [账号分散管理策略](/wiki/concept/account-dispersion-strategy.md)，即准备多个个人账号分别管理不同的主页与 BM，以防止单点故障导致整体业务瘫痪。

## 参见
- [账号分散管理策略](/wiki/concept/account-dispersion-strategy.md)
- [Facebook 广告三层级架构](/wiki/concept/facebook-ad-three-tier-structure.md)