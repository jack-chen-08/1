# /api/sai/ 权限矩阵（5 角色 × 16 路由，200/403/404 实测）

图例：200=允许；403=角色无该权限；404=对象不在调用者数据范围内（不泄漏存在性）。

| 用例 | 方法 | 路径 | sales_a | sales_b | manager | finance | nobody |
|---|---|---|---|---|---|---|---|
| leads.list | GET | `/api/sai/leads` | 200 | 200 | 200 | 403 | 403 |
| leads.read.own | GET | `/api/sai/leads/1001` | 200 | 404 | 200 | 403 | 403 |
| leads.read.other | GET | `/api/sai/leads/1003` | 404 | 200 | 200 | 403 | 403 |
| leads.dedup | POST | `/api/sai/leads/1001/dedup` | 200 | 404 | 200 | 403 | 403 |
| leads.duplicates | GET | `/api/sai/leads/1001/duplicates` | 200 | 404 | 200 | 403 | 403 |
| leads.resolve | POST | `/api/sai/leads/1001/duplicates/1002/resolve` | 200 | 404 | 200 | 403 | 403 |
| visits.list | GET | `/api/sai/visits` | 200 | 200 | 200 | 403 | 403 |
| visits.create.other | POST | `/api/sai/visits` | 404 | 200 | 200 | 403 | 403 |
| quotes.list | GET | `/api/sai/quotes` | 200 | 200 | 200 | 200 | 403 |
| quotes.create | POST | `/api/sai/quotes` | 200 | 404 | 200 | 403 | 403 |
| quotes.patch.other | PATCH | `/api/sai/quotes/9002` | 404 | 200 | 200 | 403 | 403 |
| quotes.approve.L1 | POST | `/api/sai/quotes/9001/approve` | 403 | 403 | 200 | 403 | 403 |
| quotes.approve.L3 | POST | `/api/sai/quotes/9003/approve` | 403 | 403 | 403 | 200 | 403 |
| tasks.callback.own_org | POST | `/api/sai/tasks/task-org1-1/review-callback` | 200 | 200 | 200 | 200 | 403 |
| tasks.callback.other_org | POST | `/api/sai/tasks/task-org2-1/review-callback` | 404 | 404 | 404 | 404 | 404 |
| notes.summarize.own | POST | `/api/sai/notes/summarize` | 200 | 404 | 200 | 403 | 403 |

共 16 个用例 × 5 个角色 = 80 次交叉调用。
