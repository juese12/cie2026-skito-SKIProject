# 开源 PPA 实施与操作记录

评阅报告以同一版 `VIMacU` 的无 `vdot`、有 `vdot` 为对照，覆盖布局前面积、时序和门级活动功耗，以及统一外框下布局布线后的面积和时序。报告也列出当前 `VDot8` 支路在三种负载下的功耗估算。[开源 PPA 分析](vdot模块级开源PPA分析报告.md)

## 文件及用途

| 文件 | 用途 |
| --- | --- |
| `stage3/synthesis/prepare.py` | 从当前生成 RTL 提取依赖，构造集成基线，生成点积输入及完整 128 位参考 |
| `stage3/synthesis/check-vimac.py` | 在相同普通乘法刺激下检查两版 `VIMacU` 的功能端口 |
| `stage3/synthesis/map.sh` | 设置设计边界，执行 Yosys 与 ABC 映射、缓冲和网表检查 |
| `stage3/synthesis/timing.tcl`、`analyze.sh` | 设置共同约束，报告全局建立路径及固定操作码下的结果路径 |
| `stage3/synthesis/dot-replay.cpp`、`replay.sh`、`power.tcl` | 回放点积网表，检查输出并生成 SAIF、CSV 和库表功耗 |
| `stage3/synthesis/vimac-replay.cpp`、`vimac-power.sh`、`vimac-power.tcl` | 用相同普通乘法及空闲序列驱动两版完整网表，核对有效输出并记录功耗 |
| `stage3/synthesis/collect-vimac-power.py` | 核对配对输入活动和输出，检查活动标注并归档功耗明细 |
| `stage3/synthesis/stage-pins.py`、`stage-timing.tcl` | 从映射网表定位点积寄存器，对 e8、e16 逐段执行静态时序检查 |
| `stage3/synthesis/physical.sh`、`physical.sdc`、`physical.tcl` | 对两份网表采用相同的常量单元、端口约束、固定引脚及布局布线脚本，并保存各阶段检查点 |
| `stage3/synthesis/physical-supply.tcl`、`physical-final-audit.tcl`、`physical-annotation-connectivity.tcl` | 检查新增单元的供电连接，读回 SPEF 验证时序和寄生覆盖，并检查电源网几何连通性 |
| `stage3/synthesis/physical-layout.py`、`stage3/reports/figures/ppa/布局对照.png` | 读取最终 DEF，核对信号引脚并绘制两版布局密度图 |
| `stage3/int8-gemv/capture-energy.py`、`stage3/synthesis/gemv-energy-ports.py` | 复用已编译整核模型，按布线网表生成统一的端口表，只读采集 GEMV 调用的接口和 ROB 事件 |
| `stage3/synthesis/gemv-energy-build.sh`、`gemv-energy-replay.cpp`、`gemv-energy-power.tcl`、`gemv-energy.py` | 验证等价任务窗口、回放最终网表、检查活动覆盖和报告功耗 |
| `stage3/logs/ppa-open/vimac_baseline/`、`vimac_current/` | 同库综合面积、时序原始记录 |
| `stage3/logs/ppa-open/dot_i1_h1/` | 当前点积支路的门级回放、功耗原始记录和压缩 SAIF |
| `stage3/logs/ppa-open/vimac-power/`、`vdot-stage-timing/` | 两版相同负载的集成功耗、压缩活动文件及当前点积各级时序 |
| `stage3/logs/ppa-open/physical-pair/` | 布局布线日志、最终路径与供电检查、统计数据和布局坐标 |
| `stage3/logs/ppa-open/gemv-power/` | 两组等价任务窗口、压缩活动、功耗与覆盖清单、回放日志 |

## 实施过程与复核

1. 从正式构建生成的 SystemVerilog 派生基线和当前版的测试顶层。基线保留普通乘法子模块和结果合并，固定点积选择并移除点积实例。两版调试侧带接线相同。
2. 用 Verilator 回放 512 拍普通乘法刺激。两组功能接口输出一致，其中 205 拍有有效输出。
3. 初次映射检查将展平元数据列为内部未映射单元，随后在映射检查前移除该元数据。集成初测发现高扇出路径，正式映射对两版使用相同的 ABC 缓冲与尺寸调整设置。
4. 用 OpenSTA 分析布局前网表。通过综合网表核对全局最差路径的源、目的寄存器，并记录固定 `vmul` 和固定 `vdot` 的结果端口路径。
5. 用当前 `VDot8` 门级网表回放连续、交替和稳定空闲三种输入。两组有点积的负载共校验 288 个完整输出，功耗三组均核对 52,582 个活动标注引脚。用归档 SAIF 复算交替负载，与原报告一致。
6. 评阅版的表格以两版综合和时序日志、当前支路功耗日志为依据。功能图复用当前模块的实测波形。
7. 复用原来两版映射网表，生成连续普通乘法、间歇普通乘法和稳定空闲三个等长序列。对两版的 736 个顶层输入位逐项比较 SAIF 停留时间和翻转数，并核对所有有效乘法的完整 128 位结果及写回控制。
8. 在当前映射网表中按 RTL 网名确认 256 个乘积位、35 个归约位及第二级位宽寄存器。分别给定 e8、e16 选择条件，报告输入到乘积、乘积到归约、位宽选择到结果和归约到结果的最差路径。
9. 将两版连续组的压缩 SAIF 分别送回 OpenSTA，功耗输出与原始日志一致。分级时序及三组功耗表的数据核对通过，文档链接与历史材料保留检查通过。[集成功耗汇总](../logs/ppa-open/vimac-power/summary.json) · [分级时序汇总](../logs/ppa-open/vdot-stage-timing/summary.json)
10. 对两份映射网表插入 Nangate45 常量驱动单元。采用同一版 OpenROAD 可执行文件和官方 Nangate45 平台，核对 Liberty 与原对照逐字节一致。两版固定外框、信号引脚、供电网、时序和路由约束。[Nangate45 平台文件](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/master/flow/platforms/nangate45)
11. 初次详细布线时，工具将 `zero_` 判为非专用的地网并退出。逐项核对该网的标准单元引脚和顶层端口均为空后，删除空网，从两版各自的全局布线检查点恢复。脚本保留空网判定，遇到实际连接即报错。两版最终详细路由违规数为 0。[基线路由日志](../logs/ppa-open/physical-pair/baseline/route-recovery.log) · [当前版路由日志](../logs/ppa-open/physical-pair/current/route-recovery.log)
12. 复核布局和时序修复新插入的单元，发现部分 VDD/VSS 引脚需要重新绑定。补齐后，把修正前后的 DEF `COMPONENTS`、`PINS`、`NETS` 段逐项比较，并确认未改变位置、引脚或信号走线。两版的电源网形状连通检查通过。复跑脚本将供电连接补在全局布线前，并保留最终检查。[基线供电连接](../logs/ppa-open/physical-pair/baseline/supply.log) · [当前版供电连接](../logs/ppa-open/physical-pair/current/supply.log)
13. 读取最终 ODB 与 OpenRCX 提取的 SPEF，两版建立、保持结果均与初次读回一致。比对两份 DEF 的 887 个信号引脚坐标和层。归档复核材料时将日志中的本地路径改为相对名称，完整日志、DEF、ODB、Verilog 和 SPEF 保存在 `stage3/synthesis/build/physical-pair/`。[物理统计汇总](../logs/ppa-open/physical-pair/summary.json) · [基线最终检查](../logs/ppa-open/physical-pair/baseline/final-audit.log) · [当前版最终检查](../logs/ppa-open/physical-pair/current/final-audit.log)
14. 复用已有整核 GEMV 探针镜像和模型，只重新链接接口采集包装。对两组输入检查差分、九次调用的 ROB 边界及四个结果，截取标准 RVV、随后四行 `vdot` 和启动后首次四行 `vdot` 的测量窗口。种子 101 的九次调用及 60 条点积事件与原探针记录一致。每份回放截取前 64 拍作为预热，并在窗口内对两种时钟相位核对握手和完整有效输出。
15. 首轮活动核对发现 Verilator 把窗口首帧的高电平计作一次翻转，且部分布线网的单比特总线在 SAIF 中写成标量名。回放新增零时长首帧快照，用同名信号的初值计数修正起点，并按布线网表补齐 `[0]` 的别名。复核时钟占空比、准确翻转次数和端口活动覆盖，检查未标注项仅为时钟树空载输出与两个供电端口。
16. 用修正后的 SAIF 与原始 SPEF 完成八次功耗估算。两组 RVV 对照逐一核对 736 位输入活动。把一份归档的压缩 SAIF 直接读回 OpenROAD，功耗和覆盖清单与原结果逐字节一致。交付归档保留裁剪后的接口样本、功耗日志、活动核对和压缩 SAIF。[GEMV 功耗日志示例](../logs/ppa-open/gemv-power/seed101/current-dot.power.log)

本轮在单个典型工艺角完成详细路由规则检查、电源网连通检查、寄生回标 STA，以及单个 `VIMacU` 的 GEMV 窗口平均功耗估算。Nangate45 是供研究和工具流程评估使用的公开平台。制造规则检查、LVS、多工艺角时序和压降需要对应的工艺数据与负载。

## 复跑命令

从作品根目录执行。准备生成 RTL、公开 Nangate45 Liberty、Yosys 与 ABC、OpenSTA 3.2.0、Verilator 5.048。功耗步骤要求 OpenSTA 支持 `read_saif`，Verilator 支持 `--trace-saif`。使用新的工作目录。

```bash
ppa_work=/tmp/skito-ppa-review
ppa_lib=/path/to/NangateOpenCellLibrary_typical.lib
ppa_rtl=../XiangShan/build/sew16-fixed8/rtl
ppa_src=stage3/synthesis

python3 "$ppa_src/prepare.py" --rtl "$ppa_rtl" --out "$ppa_work"
python3 "$ppa_src/check-vimac.py" "$ppa_work"

for variant in vimac_baseline vimac_current; do
  bash "$ppa_src/map.sh" "$ppa_work" "$ppa_lib" "$variant"
  bash "$ppa_src/analyze.sh" "$ppa_work" "$ppa_lib" "$variant"
done

yosys -Q -T -p "read_liberty -ignore_miss_func -ignore_miss_dir -ignore_miss_data_latch \"$ppa_lib\"; write_verilog -noattr \"$ppa_work/cells.v\"" > "$ppa_work/cells.log"
bash "$ppa_src/map.sh" "$ppa_work" "$ppa_lib" dot_i1_h1
bash "$ppa_src/replay.sh" "$ppa_work" dot_i1_h1
bash "$ppa_src/analyze.sh" "$ppa_work" "$ppa_lib" dot_i1_h1
```

综合目录中的 `synthesis.log`、`timing.log` 和 `*.power.log` 可直接核对表格，逐拍输入和输出核对见 `*.txt` 与 `*.csv`。计算明细和原始记录入口均列在主报告。

在已有两版映射网表和单元行为模型之后，可追加集成单元的同负载功耗和点积各级时序。

```bash
ppa_power=$(mktemp -d /tmp/skito-vimac-power.XXXXXX)
for variant in vimac_baseline vimac_current; do
  bash "$ppa_src/vimac-power.sh" "$ppa_work/$variant/mapped.v" \
    "$ppa_work/cells.v" "$ppa_lib" "$ppa_power/$variant"
done
python3 "$ppa_src/collect-vimac-power.py" "$ppa_power" /tmp/skito-vimac-power-results

export PPA_LIBERTY="$ppa_lib"
export PPA_MAPPED="$ppa_work/vimac_current/mapped.v"
export PPA_STAGE_PINS="$ppa_work/stage-pins.tcl"
python3 "$ppa_src/stage-pins.py" "$PPA_MAPPED" "$PPA_STAGE_PINS"
for mode in 0 1; do
  PPA_SEW16="$mode" sta -no_init -no_splash -exit "$ppa_src/stage-timing.tcl" \
    > "$ppa_work/stage-$mode.log"
done
```

### 布局布线与最终复核

复用前面两版映射网表，准备 PATH 中的 Yosys、OpenROAD。平台目录指向 OpenROAD-flow-scripts 的 `flow/platforms/nangate45`，其中包括 LEF、Liberty、布线和寄生规则。这次运行从公开 ORFS 容器提取 OpenROAD 可执行文件，`openroad -version` 返回 `unknown`。作图复用仓库内的绘图库，输出 PNG 时需 librsvg、Cairo 和中文字体。

```bash
ppa_src=$(realpath stage3/synthesis)
ppa_phys=$(mktemp -d /tmp/skito-vimac-physical.XXXXXX)
export PPA_PLATFORM=/absolute/path/to/flow/platforms/nangate45
export PPA_THREADS=6
cmp "$ppa_lib" "$PPA_PLATFORM/lib/NangateOpenCellLibrary_typical.lib"

for variant in baseline current; do
  ppa_run="$ppa_phys/$variant"
  bash "$ppa_src/physical.sh" "$ppa_work/vimac_${variant}/mapped.v" "$PPA_PLATFORM" "$ppa_run"
  (
    cd "$ppa_run"
    PPA_AUDIT_DB=routed.odb openroad -no_init -no_splash -exit \
      "$ppa_src/physical-supply.tcl" > supply.log 2>&1
    openroad -no_init -no_splash -exit "$ppa_src/physical-final-audit.tcl" > final-audit.log 2>&1
  )
done

python3 "$ppa_src/physical-layout.py" \
  "$ppa_phys/baseline/routed-connected.def" \
  "$ppa_phys/current/routed-connected.def" \
  "$ppa_phys/layout.svg" "$ppa_phys/layout.json"
```

如已有全局布线检查点，可进入相应工作目录，在同一组环境变量下用 `PPA_START=global openroad -no_init -no_splash -exit "$ppa_src/physical.tcl"` 续跑。检查点为 `global.odb`。已有完整布线时用 `PPA_START=routed` 单独复算寄生和时序。

### 等价 GEMV 任务的布线后功耗

从作品根目录运行。采集使用 GEMV 应用测试的已有镜像、参考模拟器、`sew16-events` 模型档案和 `sew16-perf-events` 包装。复核功耗时，可直接用支持 SAIF 的 OpenROAD 读取归档活动。下面用种子 101 的后续四行 `vdot` 作例子，窗口边界见同目录中的 `windows.json`。重新执行过上节布局布线时，从该步骤的 `$ppa_phys/current` 读取 ODB 和 SPEF。

```bash
ppa_src=stage3/synthesis
ppa_routed="$ppa_src/build/physical-pair/current"
ppa_check=$(mktemp -d /tmp/skito-gemv-power.XXXXXX)
export PPA_LIBERTY="$ppa_lib"
export PPA_ROUTED_DB="$ppa_routed/routed-connected.odb"
export PPA_SPEF="$ppa_routed/routed.spef"
export PPA_SAIF=stage3/logs/ppa-open/gemv-power/seed101/current-dot.saif.gz
export PPA_ACTIVITY_AUDIT="$ppa_check/coverage.log"
openroad -no_init -no_splash -exit "$ppa_src/gemv-power-report.tcl" > "$ppa_check/power.log"
```

计算窗从开始保护指令提交到结束保护指令进入后端，预热期单独回放。功耗脚本加载布线数据库、时钟树、SPEF 和对应窗口的 SAIF，报告单元内部、互连切换、漏电和总功耗。复核无 `vdot` 版本时，将 ODB、SPEF 切换到 `baseline`，活动文件使用 `baseline-rvv.saif.gz`。
