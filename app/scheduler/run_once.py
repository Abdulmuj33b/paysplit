import asyncio
import json
import logging
import sys

from app.scheduler.worker import (
    run_salary_cycle_batch,
    run_payout_reconciliation_batch,
)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        salary_results = run_salary_cycle_batch(batch_size=50)

        payout_results = asyncio.run(
            run_payout_reconciliation_batch(batch_size=50)
        )

        report = {
            "salary_allocation": salary_results,
            "payout_reconciliation": payout_results,
        }

        print(json.dumps(report, indent=2, default=str))

        if salary_results["failed"] or payout_results["failed"]:
            sys.exit(1)

    except Exception:
        logging.exception("PaySplit worker execution failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
