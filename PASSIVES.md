# 流派被动与配装结算

本次核对 [VirtualCircle 数据快照 cdcb4aa](https://github.com/PackageInstaller/DataTable/tree/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData)。12 台常规机体共有 24 个流派、480 条技能记录，其中 288 条引用被动技能，按执行图去重后有 192 张。另检查了两个通用初始技能。以下是配置和执行图分析，未在客户端逐项复测。

## 哪些效果影响推荐摆法

**常驻失效。** 在上述执行图中，发现两条常驻关闭四维属性的路径，均属于永雏塔菲。[不灭之塔](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990009031.json)的节点 0 → 1 → 2 和[至高之塔](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990009011.json)的节点 13、14 都会关闭闪避开关（104），并压低最终闪避（112）。因此选定塔菲就将有效闪避设为 0，基础输入和贴卡拼点都无法绕过。其他机体照常参与队伍闪避最大值。若只有塔菲上阵，队伍最低项为 0，该项基准也为 0 时按原规则得 0 分，不重分配这 10 分。

**开局层数可选。** 开启「计入开局固定层数」时，按默认层数增益系数 1 和未受压制的情形，加入下表的初始增益。三个流派均在事件 7 上监听首次触发，允许后台触发。这里的开局指初始层数生效后的估算，不承诺首次对抗一定读到这些数值。

| 角色与流派 | 意志要求 | 执行图与层数 | 计入四维 |
| --- | ---: | --- | --- |
| 星瞳 · 七杀 | 0 | [小星星](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990003001.json)给 4 层 3001，每层各 20 | 格挡 +80、闪避 +80 |
| 扇宝 · 铁壁 | 210 | [心眼](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990005006.json)给 3 层 5001，每层 40 | 格挡 +120 |
| 折原露露 · 大馋麂子 | 0 / 540 | [饥饿](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990010001.json)给 10 层 10001。[麂不择食](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990010005.json)技能等级 2 将层数状态改为 1，每层从 30 提升到 40 | 会心 +300 或 +400，取达到的最高档 |

**推荐属性决定配卡偏好。** 先按实际拼点求全队最高三项之和，再加上「全盘总星 × 符合偏好的相邻机体与卡牌组合数 × 偏好比例」，合并折算为综合评分中的 45 分。每对机体和卡只算一次。即便该项的全队最高值来自队友，也能鼓励把对应的卡贴给偏好该类卡的角色。基础拼点、开局层数和远处卡牌没有偏好奖励。比例由计算器设置，游戏数据只提供推荐方向。

例如星瞳·破军和折原露露·大馋麂子各有一个独立的相邻卡位，总星 100★。破招卡贴星瞳、会心卡贴露露，默认额外计入 2 × 100 × 25% = 50 拼点。对调两张卡后两人都不匹配，偏好收益为 0。面板按实际摆法结算，奖励不写回四维。

## 24 个流派逐项核对

点击流派名可查看这个流派的初始被动执行图。表中说明包含部分后续解锁技能。「提示」只帮助判断触发条件，不计入攻防或四维。所有流派的进攻、生存、辅助担当均按 [README](README.md#机体和流派) 独立结算。

| 角色 | 流派 | 推荐 | 初始被动和相关条件 | 除担当和推荐权重外的处理 |
| --- | --- | --- | --- | --- |
| 星瞳 | [七杀](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990003001.json) | 会心/闪避 | 小星星｜开局 4 层，每层格挡、闪避各 +20，消耗后会降低。 | 可选开局层数 |
| 星瞳 | [破军](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990003021.json) | 破招 | 小黑星｜队伍每消耗 1 行动值获得 2 层黑星，每层攻击 +1%。 | 提示 |
| 七海Nana7mi | [心之渊](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990004001.json) | 格挡 | 压力｜每损失 20% 抗压获得 1 层脆鲨，每层提升格挡。私人领域检查自身格挡是否最高，可并列。 | 提示 |
| 七海Nana7mi | [鲨之海](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990004021.json) | 破招 | 鲨意｜破招和直伤可叠撕咬，攻击收益看站位。鲨影奇袭检查自身破招是否最高，可并列。 | 提示 |
| 扇宝 | [铁壁](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990005001.json) | 格挡/闪避 | 蓄势｜每闪避 3 次获得 2 层内劲，每层格挡 +40。意志达到 210 时，心眼开局给 3 层。 | 可选开局层数 |
| 扇宝 | [霸摔](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990005021.json) | 任意 | 攻势｜连携攻击或连携追击可获 2 层拳势，每层全队破招 +20。 | 提示 |
| 恬豆发芽了 | [战豆](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990006001.json) | 会心/破招 | 洞察｜连携命中获得 2 层宇宙，初始每层全队闪避 +30。 | 提示 |
| 恬豆发芽了 | [奶豆](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990006021.json) | 闪避 | 试探｜在 1 号位登场获得 3 层豆蔻，基础每层闪避 +50。 | 提示 |
| 雫るる | [砥牙](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990007001.json) | 任意 | 牙仙｜抗压大于 0 时为 1 号位分担伤害。意志 3000 后，后台可在对抗时支援对应拼点。 | 提示 |
| 雫るる | [武牙](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990007021.json) | 闪避/会心 | 鸣鞘｜进入 1 号位获得 2 层刃魂，每层增伤 1%。 | 提示 |
| 东爱璃Lovely | [圣恩](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990008001.json) | 格挡 | 圣衣｜首次登场获得 10 层圣衣，受伤消耗层数并减伤。 | 提示 |
| 东爱璃Lovely | [王道](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990008021.json) | 任意 | 前偶像｜1 号位受伤时有 30% 概率获得闪耀，给 1 号位减伤。 | 提示 |
| 永雏塔菲 | [不灭之塔](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990009031.json) | 格挡 | 抗压喵｜闪避恒为 0。抗压比例高于对手时基础格挡 +15%，否则 −5%。意志 3000 时闪避策略可借用格挡。 | 闪避归零 |
| 永雏塔菲 | [至高之塔](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990009011.json) | 任意 | 加油喵｜闪避恒为 0。连携上限提高，招式初始被封印。 | 闪避归零 |
| 折原露露 | [大馋麂子](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990010001.json) | 会心 | 饥饿｜开局 10 层，每层会心 +30，意志达到 540 后每层 +40。会心时转移层数。 | 可选开局层数 |
| 折原露露 | [好大哥](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990010021.json) | 破招 | 忠肝｜连携和吞吃可叠义气，提升破招。患难相随要求自身破招全队最高，可并列。 | 结果核对全队最高 |
| 雪糕cheese | [运筹帷幄](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990011021.json) | 破招/会心 | 长生劫｜处于 2、3 号位时自身破招、会心减半，1 号位获得原值的 25%。未指定战斗站位，不折算。 | 提示 |
| 雪糕cheese | [以身入局](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990011001.json) | 闪避/格挡 | 人生如棋｜在 1 号位时，双方消耗行动值有概率落子，影响后台增伤和前排减伤。 | 提示 |
| 早稻叽 | [怠惰之罪](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990012021.json) | 无 | 慵懒｜连携或噩梦连击命中时施加睡意，降低目标伤害。 | 提示 |
| 早稻叽 | [贪婪之罪](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990012001.json) | 会心/破招 | 小恶魔｜开局消耗抗压，命中后恢复。贪心要求会心全队最高，可并列。 | 结果核对全队最高 |
| 白神遥Haruka | [傻子前辈](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990013001.json) | 任意 | 可爱豹击｜我方行动时随机获得 5 或 8 层豹击率，基础效果为全队增伤。 | 提示 |
| 白神遥Haruka | [幸运豹豹](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990013021.json) | 会心/破招 | 豹言暴语｜双方破招、会心可叠豹复心，提升自身伤害。 | 提示 |
| 宣小纸不怕火 | [不灭之纸](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990018001.json) | 格挡 | 纸历｜首次登场获得 12 层真纸棒，初始每层格挡 +40，受伤会掉层。 | 提示 |
| 宣小纸不怕火 | [冲锋之骑](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990018021.json) | 会心 | 骑士精神｜己方首次破防时获得 6 层信条，初始每层会心 +40。 | 提示 |

## 容易误算的条件

- **策略替代和常驻闪避分开处理。** 不灭之塔意志 3000 解锁[一菲应战](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990009050.json)。策略匹配时才以僵持用格挡（186）替代僵持用闪避（185），没有恢复正常闪避（112）。当前按常规四维评分，只提示替代，不重复计格挡。不灭之塔的基础格挡浮动读取双方当前抗压比例，比较节点为严格大于，分支参数为 +15% 和 −5%，不能常驻加 15%。
- **站位有实际含义。** [长生劫](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990011021.json)在 2、3 号位先给 1 号位加原破招、会心的 25%，再扣自身各 50%，回到主位会重置。不能把候选编号、盘面坐标当作战斗站位。[牙败！](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990007020.json)同样要求后台，在对抗事件中只给主位对应僵持属性加值。图中参数 fpAttrTransferRat 为 0.30，技能简述写 20%，暂不计分。
- **并列最高和严格最高不同。** [患难相随](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990010023.json)在意志 60 解锁，按自身破招与三个位置逐一比较。[贪心](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990012006.json)在意志 210 解锁，比较会心。两者用大于等于，结果区只提示当前拼点是否达到要求，不保证战斗中触发。[私人领域](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990004007.json)和[鲨影奇袭](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990004023.json)比较的是自身各项，另有失去抗压或连携值条件。保留用户手选的严格最高约束。
- **临时减益和层数压制。** [直面恐惧](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990012005.json)有条件修改破招的节点，[豹豹常数](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990013005.json)会按目标与在场状态压制层数增益，都不应全局清零。[纸历](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990018001.json)还要判断登场、充能和首次状态，不能给所有候选固定加 480 格挡。
- **文案与数值冲突。** [洞察](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990006001.json)将 nGainCnt 接到加层节点，该版本参数值为 2，旧描述写 3。[小恶魔](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Configs/Buff/990012001.json)用 fpGrdSelfRat 扣当前抗压，参数约 20%，旧描述写 10%。这些不会改写配装时的基础面板。尚未建模攻击顺序、回合内移位、敌方属性或概率收益。

## 核对路径

[流派表](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Tables/style_tbcharacterstyle.json)按机体和流派编号关联[意志解锁表](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Tables/passiveskill_tbnumericskill.json)。用 pSkillID、pSkillLevel 对应[技能参数](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Tables/passiveskill_tbpassiveskill.json)，沿 graph_id 检查事件、条件、目标、输入与重置连接。[层数表](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Tables/token_tbtoken.json)同时区分 Type 和 State，数值编号对应[芯盒属性定义](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Tables/board_tbchessnumericconf.json)和[战斗数值定义](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/Tables/numeric_tbnumeric.json)。解锁顺序见 [GetUnlockedNumericSkills](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/HotfixDecompiled/Game.Battle.Function/VGame.Battle.Function/TeamPresetComponentSystem.cs#L3778-L3878)，担当结算见 [CalcCharacterNumericSkill](https://github.com/PackageInstaller/DataTable/blob/cdcb4aaf157a1095b454706fc4ce4bac2a5f7032/MasterData/HotfixDecompiled/Game.Battle.Function/VGame.Battle.Function/DetailChessSystem.cs#L2696-L2838)。
