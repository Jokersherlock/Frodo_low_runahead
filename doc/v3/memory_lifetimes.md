# v3 全流程存储生命周期参考

日期：2026-10-20。**内部设计记录，供后续论文构思和重绘参考，不是投稿插图或论文正文。**
对应当前四路 v3、非流式输入、零大矩阵搬移方案；不包含已停止的 B-stream 实验。
图中的横轴是执行阶段，不按周期比例绘制；同一格内的多个动作按指令先后执行，不代表同时执行。
图表按当前源代码整理，并核对地址与宏指令顺序，不构成新增的完整规模 RTL/KAT 验证。

## 1. 图索引与阅读方式

- [三种操作总览 PNG](assets/memory_lifetimes/overview.png)
- [KeyGen PNG](assets/memory_lifetimes/keygen.png) / [可编辑 SVG](assets/memory_lifetimes/keygen.svg)
- [Encap PNG](assets/memory_lifetimes/encap.png) / [可编辑 SVG](assets/memory_lifetimes/encap.svg)
- [Decap PNG](assets/memory_lifetimes/decap.png) / [可编辑 SVG](assets/memory_lifetimes/decap.svg)
- [地址及九个程序的源码核对记录](assets/memory_lifetimes/source-check.json)

图中 `W` 为写入，`R` 为读取，`RW` 为原位更新，`H` 为仍需保留，`D` 为已无后续算法读取。
`D` 不表示已清零，也不表示当前程序一定复用这块空间；未被覆盖的旧数据仍留在物理 RAM 中。
空白格表示该算法在此阶段尚未使用该区域，不保证物理内容为零。
一格出现 `E -> B` 表示同一地址上的逐步覆盖，不是两份矩阵并存。

## 2. 物理存储与统计边界

| 项目 | 实际组织 | 统计与用途 |
| --- | --- | --- |
| RAM0 | 4096 x 64 bit，32 KiB 可寻址数据 | 8 个 BRAM36 等效；B/E、S/S' 及小区域 |
| RAM1 | 3072 x 64 bit，24 KiB 可寻址数据 | 6 个 BRAM36 等效；实现拆为 2048 + 1024 字，避免补齐到 4096 |
| 数据 RAM 合计 | 7168 个 64-bit 字，56 KiB | 14 个 BRAM36 等效；不能把 14 x 36 Kb 全部视作软件可寻址数据 |
| 宏指令 ROM | 512 x 28 bit | 与微指令 ROM 合计额外 1 个 BRAM36 等效 |
| 微指令 ROM | 256 x 31 bit | 独立于两块数据 RAM；不是 RAM1 的 microentry 小表本身 |
| 描述符、微程序入口小表 | 位于数据 RAM 尾部 | 已包括在 14 个数据 BRAM 中，不能再计一份 |
| 运算行累加状态 | 128 bit FF，两个 64-bit 寄存器 | AS+E 和普通 MATMUL 复用；不是 S/B 操作数预取缓存 |
| Keccak 原有局部 RAM | 既有 distributed RAM | 计入相应 LUTRAM 资源，不属于上述 14 块数据 BRAM |
| Hash 输出缓存 | 此前优化的输出缓存：FF 或 LUTRAM | 两种版本不改变本文件的矩阵布局；不把其他寄存器改成 LUTRAM |

`A` 由 `SHAKE128(row_index || seedA)` 按需生成，不分配完整 A 矩阵区域。
SHAKE 内部状态和输出缓存仍是硬件存储，不能因其不占数据 BRAM 就省略资源统计。
当前总 BRAM 是 **14 数据 + 1 指令 = 15 个 BRAM36 等效**。

## 3. 固定地址布局

以下均为 **64-bit 字地址**，两端包含；换成字节地址时乘 8。
地址按最大 n=1344 固定，较小参数集只减少区域内的有效数据，不移动后面的区域。

### RAM0

| 字地址 | 字节数 | 名称 | 跨阶段用途 |
| --- | ---: | --- | --- |
| 0..2687 | 21504 | B | KeyGen：E -> B；Encap/Decap：输入的公钥矩阵 B |
| 2688..4031 | 10752 | S | KeyGen：S；Encap：S'；Decap：S -> S' |
| 4032..4047 | 128 | descriptors | 16 个矩阵/缓冲区描述符，不与矩阵覆盖 |
| 4048..4063 | 128 | M | Decap：C 的副本 -> M=C-B'S -> Decode 的输入；结束时前 16/24/32 B 写入 ss |
| 4064..4079 | 128 | encoded_mu | Encode(mu)，之后参与形成 C/C' |
| 4080..4081 | 16 | seedA | 公钥固定种子位置；KeyGen 最后从 RAM1 小区复制至此 |
| 4082..4089 | 64 | seedSE | 最大预留 64 B，三个等级有效长度为 32/48/64 B |
| 4090..4091 | 16 | z | KeyGen 输入 |
| 4092..4095 | 32 | 未分配 | 不计作已有算法数据 |

### RAM1

| 字地址 | 字节数 | 名称 | 跨阶段用途 |
| --- | ---: | --- | --- |
| 0..2687 | 21504 | E_Bprime | Encap：E' -> B'；Decap：收到的 B' -> E' -> 重算 B'' |
| 2688..2703 | 128 | C_received | Decap 收到的 C，先复制后保留原值；Encap 不使用此输入区 |
| 2704..2719 | 128 | V | E'' -> V=S'B+E'' -> C/C'=V+Encode(mu) |
| 2720..2723 | 32 | mu | Encap 的输入消息 / Decap 的 Decode 输出 |
| 2724..2731 | 64 | salt | 32/48/64 B，有效部分进入派生与密文哈希 |
| 2732..2735 | 32 | pkh | KeyGen/Encap 计算；Decap 作为输入加载 |
| 2736..2739 | 32 | k | 派生输出 k/k' |
| 2740..2743 | 32 | fallback | Decap 拒绝分支所用秘密值 |
| 2744..2747 | 32 | ss_received | Encap 最终 ss；Decap 的 H(原密文 || k') 候选 |
| 2748..2751 | 32 | ss_reject | Decap 的 H(原密文 || fallback) 候选 |
| 2752..2755 | 32 | ss_regenerated | Decap 重算候选；KeyGen 临时借前 16 B 保存 seedA |
| 2756..2759 | 32 | ss_output | 已预留，但当前 KEM 程序最终 SELECT 的目标不是此区 |
| 2760..3055 | 2368 | 未分配 | 不应画成另一个正在使用的大矩阵缓冲区 |
| 3056..3071 | 128 | microentries | opcode 到微程序入口的 16 字小表 |

RAM1 尾部总预留为 3072 B；上述小数据槽合计 576 B，入口表 128 B，中间有 2368 B 空隙。
“预留容量”“有效数据”“当前活跃数据”是三个不同概念。

### 元素布局

| 逻辑对象 | 存储表示 | 元素地址，以对应区域首字节为 0 |
| --- | --- | --- |
| B、KeyGen E，n x 8 | 16-bit，小边连续 | `2 * (8*i + j)` |
| S，n x 8 | signed 8-bit，小边连续 | `8*i + j` |
| S'，逻辑 8 x n | 以 n x 8 的转置访问布局保存，signed 8-bit | `8*i + j` 对应逻辑 `S'[j,i]` |
| E'/B'/B''，逻辑 8 x n | 以 n x 8 的转置访问布局保存，16-bit | `2 * (8*i + j)` 对应逻辑 `[j,i]` |
| C、M、E''、V，8 x 8 | 16-bit，连续 | `2 * (8*i + j)` |

S/S' 的 8-bit 紧凑存储不改变采样时每个系数消耗的 16-bit SHAKE 随机字。
S、E 共用一次连续采样流；Encap/Decap 再接 E''，不能在段边界重置 SHAKE 或丢弃剩余随机字。
n=640 的公钥/密文系数在 RAM 内仍占 16 bit，哈希时按规范流式打包为 15 bit；
转置读取和打包由地址/数据通路处理，不生成另一份完整打包矩阵。

## 4. KeyGen：原位生成 B

![KeyGen 生命周期](assets/memory_lifetimes/keygen.png)

| 阶段 | 指令/计算 | RAM0 | RAM1 | 此阶段结束后的释放条件 |
| --- | --- | --- | --- | --- |
| K0 输入 | 空闲时装载 z、seedSE，初始化描述符/入口表 | z、seedSE | 元数据 | 无算法内部主机供数 |
| K1 seedA | `digest(z)` | z 被读 | seedA 写入 `ss_regenerated` 前 16 B | z 后续不再读取；临时 seedA 必须保留 |
| K2 采样 | `sampling_program(..., e_bank=0)` | S 写到 S 区，E 直接写到 B 区 | 临时 seedA 保留 | S/E 必须保持到矩阵乘法；无额外 E 矩阵区域 |
| K3 AS+E | `AMATMUL(src0=0,src1=2,dst=1)` | 读 S；B 区 E -> B | 从临时 seedA 读入生成 A 的种子 | 每个输出行的 E 读入 128-bit 行累加器，完成后只回写一次 |
| K4 固定种子 | `MOV(src0=0,dst=13,length=2)` | seedA 固定区写入 16 B | 临时 seedA 读后可释放 | 仅移动 16 B；B/S 不搬移 |
| K5 pkh | `H(seedA || Pack(B))` | 读固定 seedA 和 B；S 保留 | pkh 写入 | B、S、seedA、pkh 可按接口读取 |

此处是核心驻留数据的规划；主机最终怎样序列化公私钥，不等于额外存在一份硬件矩阵缓存。

```mermaid
flowchart LR
    K0["K0: load z / seedSE"] --> K1["K1: seedA to RAM1 scratch"]
    K1 --> K2["K2: sample S + E into RAM0"]
    K2 --> K3["K3: E -> B in place; S stays"]
    K3 --> K4["K4: move only 16-byte seedA"]
    K4 --> K5["K5: hash seedA + B -> pkh"]
```

## 5. Encap：先完成小矩阵，再生成 B'

![Encap 生命周期](assets/memory_lifetimes/encap.png)

| 阶段 | 指令/计算 | RAM0 | RAM1 | 覆盖关系/最后一次读取 |
| --- | --- | --- | --- | --- |
| E0 输入 | 装载 seedA、B、mu、salt | B、seedA | mu、salt | B 不要求在计算途中重传 |
| E1 派生 | `pkh(0)`、`derive()` | 读 B/seedA；写 seedSE | 写 pkh、k | B 后面仍要参与 S'B |
| E2 采样 | `sampling_program(encap=True)` | 写 S' | E_Bprime 区写 E'；V 区写 E'' | S'、E'、E'' 的随机流连续，但存放于各自目的区 |
| E3 小乘法 | `MATMUL(src0=1,src1=2,dst=4,mode=1)` | 同时读 B 和 S' | V 区 E'' -> V | B 的最后一次算法读取；物理内容保持不变 |
| E4 消息编码 | `ENCDEC`、`MATADD` | 写/读 Encode(mu) | V -> C | 与 E3 分开执行；Encode 缓冲是 128 B |
| E5 大乘法 | `AMATMUL(...,dst=3,mode=1)` | 读 seedA 和 S' | E' -> B'；C 保留 | S' 最后一次读取；B' 生成在最终密文所在区域 |
| E6 最终哈希 | `H(Pack(B') || Pack(C) || salt || k)` | 无需再次读 B/S' | 读 B'、C、salt、k；ss 写 `ss_received` | B'、C、salt、ss 为可读结果 |

当前 `regenerate()` 的顺序是 **S'B+E'' -> Encode/add -> S'A+E'**。
它不是强制沿用算法伪代码中 B' 与 V 的书写顺序；图必须服从实际宏指令程序。

```mermaid
flowchart LR
    E0["E0: load B / seedA / mu / salt"] --> E1["E1: pkh, seedSE, k"]
    E1 --> E2["E2: sample S', E', E''"]
    E2 --> E3["E3: E'' -> V = S'B + E''"]
    E3 --> E4["E4: V -> C = V + Encode(mu)"]
    E4 --> E5["E5: E' -> B' = S'A + E'"]
    E5 --> E6["E6: hash ciphertext + k -> ss"]
```

## 6. Decap：原密文退出生命周期后再覆盖

![Decap 生命周期](assets/memory_lifetimes/decap.png)

| 阶段 | 指令/计算 | RAM0 | RAM1 | 必须遵守的生命周期约束 |
| --- | --- | --- | --- | --- |
| D0 输入 | 装载 B、S、seedA、pkh、fallback、收到的 B'/C/salt | B、原 S、seedA | 原 B'、原 C、pkh、fallback、salt | 一次装载后自主运行 |
| D1 解码 | `MOV(C_received -> M,16 words)`；`M=C-B'S`；Decode | M 区先得到 C 副本再更新为 M；输出 mu 到 RAM1 | 原 B' 参与乘法；原 C 不被覆盖 | 原 S 最后一次使用在 B'S，随后可被 S' 覆盖；原 B' 此时仍不能覆盖 |
| D2 原密文哈希 | `derive()`；H(原 ct || k')；H(原 ct || fallback) | seedSE 写入 | 写 k'、ss_received、ss_reject；两次读取原 B'/C/salt | **两次哈希都完成后，原 B' 才能释放** |
| D3 再采样 | `sampling_program(encap=True)` | 原 S -> S' | 原 B' -> E'；V 区写 E'' | 这是覆盖，不是搬移；不再需要原 B' 的完整副本 |
| D4 小矩阵重算 | S'B+E''；Encode(mu)；加法 | 同时读 B/S'；Encode 缓冲写/读 | E'' -> V -> C' | B 最后一次算法读取；原 C 所在独立小区保持原值 |
| D5 大矩阵重算 | `AMATMUL(...,mode=1)` | 读 seedA、S' | E' -> B''；C' 保留 | S' 最后一次读取；无原密文大矩阵的第三个缓存 |
| D6 重算哈希 | H(Pack(B'') || Pack(C') || salt || k') | M 原值已死，仍未覆盖 | 读 B''/C'/salt/k'，写 ss_regenerated | 三个短候选同时存在，完整原 B' 已不存在 |
| D7 比较 | `CHECK(src0=14,src1=0)` | 无矩阵更新 | 比较 ss_received 与 ss_regenerated | 只保留比较标志，不逐系数重读原密文 |
| D8 选择 | `SELECT(src0=14,src1=15,dst=6)` | 已释放的 M 区前 16/24/32 B -> 最终 ss | 同时读 ss_received 和 ss_reject | 接受/拒绝均走到最后，无比较失败后的提前退出 |

**算法边界：**当前采用用户选定的 `ss/ss'` 比较变体，不能在论文中默认为规范逐密文比较。
本文件只描述该实现为何能释放原 B'，不替代对该变体安全性、版本兼容性或完整 KAT 的论证。
原 C 在当前程序中事实上未覆盖，但 D2 后算法已不再读取；“数据仍在”与“必须保留”不同。

```mermaid
flowchart LR
    D0["D0: load B, S, received B'/C"] --> D1["D1: C copy; M=C-B'S; Decode"]
    D1 --> D2["D2: hash received ct with k' and fallback"]
    D2 --> D3["D3: S -> S'; received B' -> E'"]
    D3 --> D4["D4: E'' -> V -> C'"]
    D4 --> D5["D5: E' -> B''"]
    D5 --> D6["D6: hash regenerated ct -> ss'"]
    D6 --> D7["D7: compare short ss candidates"]
    D7 --> D8["D8: select final ss into dead M"]
```

## 7. 端口分配为何不需要操作数分时取数

每个数据 RAM 的 A/B 端口都可读，顶层只连接 A 口写使能，B 口只读；读延迟为两拍。
这是当前顶层接口约束，不能仅根据通用 `dual_ram` 模块具备双写接口就画成可自由双写。
下表是相应操作的数据路径，空格表示该操作不使用该端口。

| 操作 | RAM0 A | RAM0 B | RAM1 A | RAM1 B |
| --- | --- | --- | --- | --- |
| AS+E | E 行预装载 / B 行回写 | S 读 | - | seedA 吸收 |
| S'A+E' | seedA 吸收 | S' 读 | E'/B' 写 | E'/B' 读 |
| S'B+E'' | B 读 | S' 读 | E'' 行预装载 / V 行回写 | - |
| C-B'S | M 行预装载 / 结果行回写 | 原 S 读 | - | 原 B' 读 |
| Copy C -> M | M 写 | - | - | 原 C 读 |
| Encode(mu) | 编码结果写 | - | - | mu 读 |
| Add Encode(mu) | - | 编码结果读 | V/C 原位读写 | - |
| CHECK | - | - | ss_received 读 | ss_regenerated 读 |
| SELECT | M 区最终 ss 写 | - | ss_received 读 | ss_reject 读 |

AS+E 与普通 MATMUL 在乘积内循环中使用同一 128-bit 行累加状态；行预装载、累加、回写是自然计算阶段。
它们不是因 S/B 两个源操作数抢端口而交替取数。S'A+E' 使用 RAM1 B/A 的独立读写地址推进。
哈希和采样宏指令与后续矩阵宏指令按程序执行，不应把各阶段叠画成同时访问同一端口。

## 8. 容量核算：最大参数与较小参数

下表是有效矩阵数据量，后续小区域仍按固定地址预留。

| n | 一个大 16-bit 矩阵 B/E'/B' | S/S'（8-bit） | 两者合计，位于 RAM0 时 | E''/V 单份 |
| ---: | ---: | ---: | ---: | ---: |
| 640 | 10240 B | 5120 B | 15360 B | 128 B |
| 976 | 15616 B | 7808 B | 23424 B | 128 B |
| 1344 | 21504 B | 10752 B | 32256 B | 128 B |

n=1344 时：

1. RAM0：`B/E 21504 + S/S' 10752 + tail 512 = 32768 B`，刚好覆盖物理可寻址容量。
2. RAM1：`B'/E'/B'' 21504 + tail 3072 = 24576 B`，尾部有明确的小区和未分配空隙。
3. E' 与 E'' 同时存在时是 `21504 + 128 B`，不是两个 1344 x 8 的大矩阵；完整 S' 在 RAM0。
4. 原 S 与 S'、原 B' 与 E' 的不重叠生命周期，是避免第三份大矩阵的关键。
5. 小 n 的空洞不会自动压缩成更少 BRAM；当前报告针对同一个可运行三个等级的固定容量核心。

## 9. 生成、核对及后续重绘

生成脚本：[generate_memory_lifetimes.py](assets/generate_memory_lifetimes.py)。
它直接导入当前 `REGIONS`、`PORTS`、`DESCRIPTORS`、`build_program()`：

- 检查地址无重叠、容量合法，并逐一构建九个宏指令程序。
- 记录每个矩阵/搬移/比较指令的 PC、字段和程序长度。
- 检查 KeyGen 只有 2-word seedA MOV，Encap 无 MOV，Decap 只有 16-word C MOV。
- 检查 Encap/Decap 重算顺序、小候选生成在覆盖原密文之前、CHECK/SELECT 在末尾。
- 保存上述核心源文件 SHA-256，便于以后识别图表是否过期。
- 生命周期的语义分段由本文件人工整理，不声称程序自动证明了全部逐拍读写生命期。

在工程根目录运行：

```powershell
& 'C:/Users/Lenovo/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' -B doc/v3/assets/generate_memory_lifetimes.py
```

主要依据：

- [固定区域与端口定义](../../src/py/uinstv3/memory_layout.py)
- [三个操作程序](../../src/py/uinstv3/kem_programs.py)
- [S/E 连续采样顺序](../../src/py/uinstv3/phase_vectors.py)
- [矩阵打包与哈希分段](../../src/py/uinstv3/hash_program.py)
- [当前顶层 RAM 接线](../../src/rtl/v3/Frodo.v)
- [RAM1 的物理拆分](../../src/rtl/v3/Memory.v)
- [复用行累加器](../../src/rtl/v3/Control/Control.v)
- [存储时序约定](memory_timing.md)
- [当前资源/验证边界](resources_softmac.md)

后续论文可抽取“两个大区域的覆盖链 + 小候选提前计算 + 端口分配”重绘。
不要直接把本参考图的离散列宽解释成周期占比，也不要把未验证的流式容量估计混入图中。
