# 停片口述

场务沿原接口登记影片版和具名口述修订。试用时，放映员确认一个实际停点，播放席凭收到的实停单办理这一段口述，放映员最后从该拍恢复影片。实停及续片是服务记录的现场动作。原有普通口述及场末册仍按 README 的接口办理。停片口述的原件可经本页入口复领。

## HTTP 约定

继续使用 README 的两个 HTTP 服务和 JSON 错误格式。下列动作成功、查询和正常等待均返回 200。未知场次、稿次或未开办的续片单返回 404。无效输入（含不在许可空档内的停点）返回 400。身份不符、已办号改参、另开停片及终态冲突返回 409。失败或等待保留已经成立的原件和当前影片状态。

| 路径 | 服务 | 请求 |
| --- | --- | --- |
| `/hold/open` | 放映控制端，即原准备端 | `show_id`、`hold_id`、`film_beat`、`segment_id`、`revision_id` |
| `/hold/seat` | 播放席 | `hold`（完整实停单）和 `action`（`play`、`read` 或 `decline`） |
| `/hold/resume` | 放映控制端 | `show_id`、`hold_id`，凭终态口径可带 `receipt`（完整席端原执） |

`film_beat` 是影片整数拍。开单成功直接交付实停单，字段含 `show_id`、`hold_id`、`edition_id`、`film_beat`、`segment_id`、`revision_id`、`text`、`duration`、`held_beat`、`policy`、`deadline_beat`。`held_beat` 是实际停片的现场拍。`policy` 用 `deadline` 表示按截止续片，用 `terminal` 表示凭终态续片，同一服务只采用一种。按截止时 `deadline_beat` 是开单时固定的现场截止拍。凭终态时它为 `null`。

席端 `play` 办成返回 `status: played` 和 `receipt`。首执包含 `status: played`、`show_id`、`edition_id`、`hold_id`、`segment_id`、`revision_id`、`start_beat`、`end_beat`。`[start_beat, end_beat)` 是实际口述的现场拍区间。凭终态口径下可用 `decline` 在尚未首播时永久弃播，返回 `status: declined` 和弃播 `receipt`。弃播执包含 `status: declined`、`show_id`、`edition_id`、`hold_id`、`segment_id`、`revision_id`。弃播与首播只能成其一。`read` 已办时返回相同的席端结果，尚未办时返回 `status: pending`。按截止口径的首办若已来不及播完整段，或所办动作与终态冲突，返回 409。已经成功的同参动作仍可复领。

续片条件未齐时返回 `status: wait`，影片仍停在原拍。条件齐时返回 `status: resumed` 和续片 `receipt`，续片执包含 `show_id`、`edition_id`、`hold_id`、`film_beat` 和 `resumed_beat`。凭终态口径所交原执须属于本次实停。按截止口径到点可在播放席断联时续片。服务沿用值班员转交对端正式原件的使用方式。请求可以重投、迟到或交到错误场次，应用按原件身份和成功办理的参数核对。

两端用同一个单调的虚拟现场拍源。首办依据受理当拍，重投成功件沿用原拍。新接口的请求方不提交现场拍。演练可用 `hold_lab.ManualClock`，把同一个可调用的 `clock` 交给 `ProofDesk` 和 `SeatService` 的可选关键字参数。`advance_to` 在相邻动作之间推进现场钟，`running_link` 可开启环回 HTTP，并在指定路径成功受理后断开首个回包。退出该上下文即停掉该端的 HTTP 服务。重开时复用该端的 SQLite 路径和同一个现场钟。

## 一次停片演练

沿用 `examples/screening.json` 中 `riverside` 场次和 `riverside-cut` 影片版，许可空档为 `[8,10)`。在控制端用 `/put_script` 登记这段四拍口述。

```json
{"segment_id":"lantern","revision_id":"r4","text":"一盏纸灯映在河面上。水纹向两侧散开。","duration":4}
```

在现场 100 拍调用 `/hold/open`。先用影片第 10 拍应失败，再提交下列请求应取得实停单。

```json
{"show_id":"riverside","hold_id":"lantern-hold","film_beat":9,"segment_id":"lantern","revision_id":"r4"}
```

停掉控制端，推进至 103，向席端用 `action: play` 和原 `hold` 请求首播，并在该请求成功受理后截断回包。重开控制端，现场 104 拍凭 `show_id` 和 `hold_id` 请求续片，应仍停在影片第 9 拍。席端重开后重投同一 `play` 请求，原执起止应为 103、107，稿次仍为 `r4`。

截止口径的演练用 8 拍停片预算，单上截止拍为 108。席端继续离线时，控制端于 108 拍能续片。用同样的输入在独立新场分别尝试 104 和 105 拍首播，前者恰好在 108 拍结束，后者不能首播。未办的原单在 108 拍才送到也不能首播。

凭终态口径下，没有席端原执时，108 拍仍等待。军令无涉，交回原首播执后可从影片第 9 拍恢复。用同样的输入在独立新场先办弃播，凭弃播原执可续片，迟到 `play` 返回 409，`read` 可取原弃播执。两种口径各按所选行为办理，同场同号改原稿或把另一场的实停单交到本站均返回 409。
