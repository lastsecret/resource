"""Seed only a fresh demo database."""

import os

os.environ["DATABASE_URL"] = "sqlite:///demo.db"
import hub as h
from datetime import datetime, timezone, timedelta

h.initialize()
if h.board()["forms"]:
    raise SystemExit("Demo already initialized")
names = "客戶資料查詢 訂單管理 退貨申請 庫存查詢 商品維護 退款作業 門市設定 報表查詢 會員點數調整 進貨驗收 供應商維護 促銷活動設定 銷售明細查詢 倉庫調撥 出貨管理 權限管理 帳款核銷 發票作廢 月結報表 商品分類 會員註冊 盤點作業 調撥單查詢 代收款查詢".split()
actors = "Jerry Kevin Amy Alex Nina Chris Ian Doris".split()
methods = "Customer.GetCustomer Order.GetOrder Order.ListItems Order.UpdateOrder Inventory.CheckStock Order.CancelOrder Returns.CreateReturn Product.GetProduct Product.UpdateProduct Refund.SubmitRefund Store.GetStore Stock.ListStores Report.GetSales Member.UpdatePoints Receipt.CreateReceipt Supplier.GetSupplier Campaign.GetRules Sales.GetDetails Warehouse.MoveStock Shipment.GetStatus Role.ListRoles Billing.GetBalance Invoice.VoidInvoice Finance.GetMonthly Category.GetList Member.CreateMember".split()
deps = [
    [1, 2, 3],
    [2, 3, 4, 1, 5, 6],
    [1, 2, 3, 4, 7],
    [],
    [8, 9],
    [1, 2, 3, 4, 7, 8, 9, 10],
    [11, 12],
    [13, 1],
    [14, 1],
    [15],
    [16],
    [17],
    [18],
    [19],
    [20],
    [21],
    [22],
    [23],
    [24],
    [25],
    [26],
    [],
    [],
    [],
]
states = "DXBACDXDBXDADCCDDXDDAPPP"
levels = "132123121232123132122131"


def take(id, k, actor):
    assert h.claim(
        h.Claim(actor=actor, kinds=[k], taskId=id, vbRuntime=True, browser=True)
    ), id


take("PRECHECK", "PRECHECK", "Jerry")
h.complete(
    "PRECHECK",
    h.Delivery(
        actor="Jerry",
        evidence="precheck.json",
        forms=[
            h.Form(id="F%03d" % i, name=n, level="L" + levels[i - 1])
            for i, n in enumerate(names, 1)
        ],
    ),
)
for i, state in enumerate(states, 1):
    if state == "P":
        continue
    f = "F%03d" % i
    actor = {3: "Jerry", 4: "Kevin", 5: "Amy"}.get(i, actors[i % 8])
    a = f + "-1-A"
    take(a, "A", actor)
    if state == "A":
        continue
    ids = []
    for j in deps[i - 1]:
        ns, m = methods[j - 1].split(".")
        r = h.register_api(
            f,
            h.Source(
                actor=actor,
                analysisRevision=1,
                filePath="Services/" + ns + "Service.vb",
                namespace="ERP." + ns,
                method=m + "(Int32)",
            ),
        )
        api = r["apiTaskId"]
        ids.append(api)
        if r["created"] and (state != "X" or j in [4, 5, 14, 17]):
            dev = actors[(j + 2) % 8]
            take(api, "API", dev)
            if state != "X" or j == 4:
                h.complete(
                    api,
                    h.Delivery(
                        actor=dev, revision=1, evidence="contracts/" + api + ".json"
                    ),
                )
    h.complete(a, h.Delivery(actor=actor, apiIds=ids, evidence=f + "/analysis.md"))
    if state == "X":
        continue
    b = f + "-1-B"
    take(b, "B", actor)
    if state == "B":
        continue
    h.complete(b, h.Delivery(actor=actor, evidence=f + "/implementation.md"))
    t = f + "-1-C"
    take(t, "C", actor)
    if state == "C":
        continue
    score = {6: 99, 8: 85, 11: 95, 16: 90}.get(i, 100)
    h.complete(
        t,
        h.Delivery(
            actor=actor,
            evidence=f + "/comparison.json",
            cases=[
                h.Case(
                    name=("退款金額" if i == 6 and n == 99 else "情境 " + str(n + 1)),
                    result="PASS" if n < score else "FAIL",
                    critical=n == 99 and i == 6,
                )
                for n in range(100)
            ],
        ),
    )
with h.transaction(True) as c:
    for i, t in enumerate(c.execute(h.s.select(h.tasks)).all()):
        if t.lastProcessedAt:
            time = datetime.now(timezone.utc) - timedelta(minutes=3 + (i * 17) % 318)
            c.execute(
                h.tasks.update()
                .where(h.tasks.c.id == t.id)
                .values(lastProcessedAt=time.isoformat())
            )
            for n, l in enumerate(
                c.execute(
                    h.s.select(h.logs.c.id)
                    .where(h.logs.c.task == t.id)
                    .order_by(h.logs.c.id.desc())
                ).all()
            ):
                c.execute(
                    h.logs.update()
                    .where(h.logs.c.id == l.id)
                    .values(at=(time - timedelta(minutes=n)).isoformat())
                )
