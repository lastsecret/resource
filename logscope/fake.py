"""Standalone kubectl fixture. No cluster access."""
from timestamps import parse_timestamp

import sys, datetime as dt, time, json

services = ["gateway", "order-api", "member-api", "payment-api"]


def main(args):
    if "config" in args:
        print("demo-local")
        return
    if "namespaces" in args:
        print(
            json.dumps(
                {
                    "items": [
                        {"metadata": {"name": s}}
                        for s in ["uat-one", "uat-two", "prod-fz1"]
                    ]
                }
            )
        )
        return
    if "pods" in args:
        print(
            json.dumps(
                {
                    "items": [
                        dict(
                            metadata=dict(
                                name=s + "-78b9df6599-xnf2p", labels=dict(app=s)
                            ),
                            spec=dict(containers=[dict(name="app")]),
                            status=dict(phase="Running"),
                        )
                        for s in services
                    ]
                }
            )
        )
        return
    s = next(s for s in services if any(a.startswith(s + "-") for a in args))
    idx = services.index(s)
    start = parse_timestamp(
        next(a.split("=", 1)[1] for a in args if a.startswith("--since-time="))
    )

    def emit(t, n):
        msgs = [
            [
                "POST /orders received",
                "Route matched /orders",
                "Response sent · HTTP 500",
            ],
            ["Creating order #38401", "Validating customer", "Order creation failed"],
            ["GET /members/104", "Cache hit", "Customer verified"],
            ["Payment requested", "Retrying upstream", "Payment provider timeout"],
        ][idx]
        for j, offset in enumerate(
            [[0, 80, 2440], [140, 220, 2360], [260, 330, 460], [580, 1400, 2280]][idx]
        ):
            stamp = (
                (t + dt.timedelta(milliseconds=offset))
                .isoformat()
                .replace("+00:00", "Z")
            )
            lv = (
                "ERROR"
                if j == 2 and idx != 2
                else "WARN" if idx == 3 and j == 1 else "INFO"
            )
            print(
                stamp,
                json.dumps(
                    dict(
                        level=lv,
                        traceId="abc" + str(n),
                        message=msgs[j],
                        service=s,
                        thread="http-nio-8080-exec-3",
                    )
                ),
                flush=True,
            )
            if idx == 3 and j == 2:
                print(
                    stamp,
                    "java.net.SocketTimeoutException: Read timed out\n"
                    + stamp
                    + "     at demo.Payment.send(Payment.java:91)",
                    flush=True,
                )

    n = 123
    while start < dt.datetime.now(dt.timezone.utc) and n < 143:
        emit(start, n)
        start += dt.timedelta(seconds=5)
        n += 1
    if "--follow" in args:
        while True:
            time.sleep(3)
            emit(dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=2.5), n)
            n += 1


if __name__ == "__main__":
    main(sys.argv[1:])
