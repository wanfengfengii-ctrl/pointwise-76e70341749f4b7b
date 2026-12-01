# 映隙口述放映服务

社区公益放映队用本服务准备无障碍口述、按现场对时证据领播，并在场末核对观众实际听到的内容。播放席是独立进程，使用虚拟本地拍和持久实播记录。

## 运行

使用 Python 3.11 标准库和 SQLite。从项目根目录运行原回归和独立演示。

```sh
python3 -B check_project.py
python3 -B -m proof.demo
python3 -B -m proof.hold_demo
```

演示在临时目录建立两个库，在环回 HTTP 上完成领单、补证起播和场末核回。`proof.hold_demo` 另按 `HOLD.md` 演练按截止和凭终态两种停片续片口径。手动值班可依次使用以下命令，两个 `serve` 命令各占一个终端。

```sh
python3 -B -m proof.desk seed --db proof.sqlite3
python3 -B -m seat.service --db seat.sqlite3 --show riverside --edition riverside-cut --port 8766
python3 -B -m proof.desk serve --db proof.sqlite3 --seat-url http://127.0.0.1:8766 --port 8765
```

席端库在初始化时绑定一个场次和影片版。使用相同库和相同绑定可重开。准备端的 `seed` 使用 `examples/screening.json` 内的固定身份。缺项在一个事务内补齐，同身份同内容沿用，发生冲突时保留已有数据并报错。新建的具名人工修订可继续出件。席端数据由它自己的库保存。

## 一天的工作

1. 策展员按场次登记放映版、总影片拍数和人工标注的对白。登记会固定场次的版引用。
2. 口述员提交段号、具名修订、正文和试读本地拍长。勘校可以继续提交另一修订。
3. 校样员为指定场次和稿件出单。系统归并重叠或相接的对白，再计算连续许可空档。
4. 放映员领原号冻结件，完整送到绑定当场的播放席。席端重开后沿用实收原件。
5. 场务员登记片头同步标记，可以补送较早的拍对。标记以原标记号固定。
6. 放映员按当前本地拍申请起播。校样端暂停服务时仍可用已实收的证据裁决。
7. 交班员在准备端申请封册。准备端读取席端一致快照，按实际播序核回发行出处，并分列未播事项。
8. 夜班按册号查领固定记录。尚未封册且来源中断时，可在来源恢复后使用原册号重试。

## 拍点和实播

影片定义域为 `[0, total_beats)`，对白区间须为非空有界的整数半开区间。无对白时许可空档为整片，全片对白时为空表。对时关系采用 `T = a*t+b`，正斜率 `a` 和截距 `b` 接受 JSON 整数或精确有理数字符串，例如 `"3/4"`、`"-5"`。本地拍使用 JSON 整数，允许带符号以表达片头原点之前的拍点。试读拍长为正整数。标记影片拍也可表达精确有理数。

每个候选用同一关系核对全部已实收标记，并将本地口述的起拍和末拍换算成影片拍。至少有一个候选相容且每个相容候选均有单一空档覆盖整段，才记录出声。末拍等于空档右端允许。播放的 `status` 为 `played`、`wait` 或 `evidence_conflict`。后两种没有首执，原号可以继续申请。首执的 `film_span` 在相容关系共同确定区间时使用两个精确有理数字符串，不确定时为 `null`。原号首执优先复领，标记补送、原单重投和重开都保持原首次结果。

场末册的 `played` 逐条包含 `receipt` 和冻结 `origin`。`unplayed` 仅列实收未播原单，`status` 为 `not_requested`、`wait` 或 `evidence_conflict`，`local_beat` 为最近一次未成功请求的拍点或 `null`。核回读取的是本次席端快照，历史册号固定返回成册时的结果。

## HTTP 接口

所有业务接口使用 HTTP POST，路径为下表第一列，内容为 JSON 对象。成功及正常的未播裁决返回 HTTP 200。错误为 `{"error": "错误码", "message": "说明"}`。非法输入为 400，未知对象为 404，身份范围或同号内容冲突为 409，核回来源缺失为 503。

| 路径 | 服务 | 请求字段 | 成功结果 |
| --- | --- | --- | --- |
| `/put_film` | 准备端 | `show_id`, `edition_id`, `total_beats`, `dialogue`（`[[start,end], ...]`） | 固定绑定及归并对白 |
| `/put_script` | 准备端 | `segment_id`, `revision_id`, `text`, `duration` | 固定稿件修订 |
| `/issue_proof` | 准备端 | `proof_id`, `show_id`, `segment_id`, `revision_id`, `candidates`（`[{"a":1,"b":4}, ...]`） | 版本 1 冻结口述单 |
| `/get_proof` | 准备端 | `proof_id` | 原样领取冻结口述单 |
| `/accept_proof` | 播放席 | `proof`（完整冻结口述单对象） | 固定实收的原号及范围 |
| `/accept_marker` | 播放席 | `show_id`, `edition_id`, `marker_id`, `local_beat`, `film_beat` | 固定实收标记 |
| `/play` | 播放席 | `proof_id`, `local_beat` | 实播首执或当前未播裁决 |
| `/close_show` | 准备端 | `show_id`, `book_id` | 固定场末册 |
| `/get_close` | 准备端 | `book_id` | 原样领取场末册 |
| `/show_snapshot` | 播放席 | `show_id` | 同一读事务内的来件、实播及未播裁决，供交班核回 |
| `/hold/open` | 准备端 | `show_id`, `hold_id`, `film_beat`, `segment_id`, `revision_id` | 实停单 |
| `/hold/seat` | 播放席 | `hold`（完整实停单）, `action`（`play`/`read`/`decline`） | 首播、弃播或当前状态 |
| `/hold/resume` | 准备端 | `show_id`, `hold_id`, 可选 `receipt` | 等待或续片执 |

停片口述的入口、两种续片口径与演练见 `HOLD.md`；普通场和旧册接口不变。`serve` 可用 `--hold-policy deadline|terminal`（或 `HOLD_POLICY`）与 `--hold-budget`（或 `HOLD_BUDGET`，默认 8 拍）选择续片口径和停片预算。演练可运行 `python3 -B -m proof.hold_demo`。

固定样例全片 16 拍，许可空档 `[8,10)`。原单 `opening` 的本地拍长为 2，候选是 `T=2t` 和 `T=t+4`。在本地第 4 拍两者都从影片第 8 拍开始，前者的末拍为 12，因此初次需要等待。正式收到本地第 1 拍对应影片第 5 拍后，只剩第二条关系，整段 `[8,10)` 可以实播。
