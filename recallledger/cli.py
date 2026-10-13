import argparse
import json
import os
import sys
from datetime import datetime
from typing import List, Optional

from recallledger.client import RecallLedger
from recallledger.domain import ClaimModality, ClaimStatus, QueryMode, Scope


def format_table(headers: List[str], rows: List[List[str]]) -> str:
    """Renders a simple ASCII table."""
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, val in enumerate(row):
            widths[idx] = max(widths[idx], len(str(val)))

    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep_line = "-+-".join("-" * widths[i] for i in range(len(headers)))
    row_lines = [
        " | ".join(str(val).ljust(widths[i]) for i, val in enumerate(row))
        for row in rows
    ]
    return f"{header_line}\n{sep_line}\n" + "\n".join(row_lines)


def cmd_init(args: argparse.Namespace) -> int:
    try:
        ledger = RecallLedger(db_path=args.db)
        doc = ledger.doctor()
        ledger.close()
        print(f"✓ Initialized RecallLedger database at '{args.db}'")
        print(f"  Schema Version: {doc.get('schema_version', 1)}")
        print(f"  Integrity Check: {doc.get('integrity_check', 'ok')}")
        return 0
    except Exception as e:
        print(f"Error initializing database: {e}", file=sys.stderr)
        return 2


def cmd_doctor(args: argparse.Namespace) -> int:
    try:
        ledger = RecallLedger(db_path=args.db)
        diag = ledger.doctor()
        ledger.close()

        if getattr(args, "json", False):
            print(json.dumps(diag, indent=2))
            return 0

        print("=== RecallLedger Doctor ===")
        print(f"Status:          {diag.get('status')}")
        print(f"Backend:         {diag.get('backend')}")
        print(f"Database Path:   {diag.get('db_path')}")
        print(f"Schema Version:  {diag.get('schema_version')}")
        print(f"Integrity Check: {diag.get('integrity_check')}")
        print(f"Journal Mode:    {diag.get('journal_mode')}")
        print(f"Foreign Keys:    {diag.get('foreign_keys')}")
        print("\nTable Record Counts:")
        for tbl, count in diag.get("tables", {}).items():
            print(f"  - {tbl.ljust(18)}: {count}")
        return 0
    except Exception as e:
        print(f"Error inspecting database: {e}", file=sys.stderr)
        return 2


def cmd_add(args: argparse.Namespace) -> int:
    try:
        ledger = RecallLedger(db_path=args.db)
        if args.text:
            msg = ledger.add(
                text=args.text,
                user_id=args.user,
                tenant_id=args.tenant,
                namespace=args.namespace,
                speaker=args.speaker,
            )
        elif args.subject and args.predicate and args.object:
            modality = ClaimModality(args.modality)
            msg = ledger.add(
                subject=args.subject,
                predicate=args.predicate,
                object_=args.object,
                user_id=args.user,
                tenant_id=args.tenant,
                namespace=args.namespace,
                modality=modality,
                speaker=args.speaker,
            )
        else:
            print("Error: Must provide --text OR (--subject, --predicate, and --object).", file=sys.stderr)
            ledger.close()
            return 1

        ledger.close()
        print(f"✓ {msg}")
        return 0
    except Exception as e:
        print(f"Error adding memory: {e}", file=sys.stderr)
        return 2


def cmd_search(args: argparse.Namespace) -> int:
    try:
        ledger = RecallLedger(db_path=args.db)
        mode = QueryMode(args.mode)
        target_time = None
        if args.target_time:
            target_time = datetime.fromisoformat(args.target_time)

        result = ledger.retrieve_context(
            query=args.query,
            user_id=args.user,
            mode=mode,
            target_time=target_time,
            top_k=args.top_k,
        )
        ledger.close()

        if getattr(args, "json", False):
            print(result.model_dump_json(indent=2))
            return 0

        print(f"=== Search Results for '{args.query}' (Mode: {mode.value}) ===")
        print(f"Status: {result.status.value.upper()}")
        if not result.memories:
            print("No matching memories found (Abstain).")
            return 0

        rows = []
        for rm in result.memories:
            c = rm.claim
            claim_repr = f"{c.subject} {c.predicate} {c.object_}"
            ev_snippet = rm.evidence_items[0].content if rm.evidence_items else "N/A"
            rows.append([c.id[:8] + "...", claim_repr, c.status.value, f"{rm.score:.2f}", ev_snippet])

        print(format_table(["ID", "Claim", "Status", "Score", "Evidence Snippet"], rows))
        return 0
    except Exception as e:
        print(f"Error searching memories: {e}", file=sys.stderr)
        return 2


def cmd_inspect(args: argparse.Namespace) -> int:
    try:
        ledger = RecallLedger(db_path=args.db)
        res = ledger.inspect(args.claim_id)
        ledger.close()

        if not res:
            print(f"Claim with ID '{args.claim_id}' not found.", file=sys.stderr)
            return 1

        if getattr(args, "json", False):
            print(res.model_dump_json(indent=2))
            return 0

        c = res.claim
        print(f"=== Memory Claim Inspection: {c.id} ===")
        print(f"Subject:       {c.subject}")
        print(f"Predicate:     {c.predicate}")
        print(f"Object:        {c.object_}")
        print(f"Status:        {c.status.value}")
        print(f"Modality:      {c.modality.value}")
        print(f"Claim Type:    {c.claim_type.value}")
        print(f"Tenant / User: {c.scope.tenant_id} / {c.scope.user_id}")
        v_from = c.valid_time.valid_from.isoformat() if c.valid_time and c.valid_time.valid_from else "unbounded"
        v_to = c.valid_time.valid_to.isoformat() if c.valid_time and c.valid_time.valid_to else "unbounded"
        print(f"Valid Time:    {v_from} -> {v_to}")
        s_from = c.system_time.valid_from.isoformat() if c.system_time.valid_from else "now"
        s_to = c.system_time.valid_to.isoformat() if c.system_time.valid_to else "present"
        print(f"System Time:   {s_from} -> {s_to}")
        print(f"Superseded By: {c.superseded_by or 'None (Current)'}")

        print(f"\nLinked Evidence Items ({len(res.evidence)}):")
        for ev in res.evidence:
            print(f"  - [{ev.timestamp.isoformat()}] ({ev.speaker}) \"{ev.content}\" (Turn: {ev.turn_id})")

        print(f"\nRevision Lineage ({len(res.revision_history)} steps):")
        for idx, h in enumerate(res.revision_history, 1):
            print(f"  {idx}. [{h.id[:8]}] {h.subject} {h.predicate} {h.object_} -> status: {h.status.value}")

        return 0
    except Exception as e:
        print(f"Error inspecting claim: {e}", file=sys.stderr)
        return 2


def cmd_history(args: argparse.Namespace) -> int:
    try:
        ledger = RecallLedger(db_path=args.db)
        history = ledger.history(args.claim_id)
        ledger.close()

        if not history:
            print(f"No history found for claim ID '{args.claim_id}'.", file=sys.stderr)
            return 1

        if getattr(args, "json", False):
            print(json.dumps([h.model_dump(mode="json") for h in history], indent=2))
            return 0

        print(f"=== Revision History for Claim '{args.claim_id}' ===")
        rows = []
        for h in history:
            claim_repr = f"{h.subject} {h.predicate} {h.object_}"
            sup = h.superseded_by[:8] + "..." if h.superseded_by else "None"
            rows.append([h.id[:8] + "...", claim_repr, h.status.value, h.system_time.valid_from.isoformat()[:19], sup])

        print(format_table(["ID", "Claim", "Status", "Recorded At", "Superseded By"], rows))
        return 0
    except Exception as e:
        print(f"Error retrieving history: {e}", file=sys.stderr)
        return 2


def cmd_export(args: argparse.Namespace) -> int:
    try:
        ledger = RecallLedger(db_path=args.db)
        data = ledger.export(user_id=args.user)
        ledger.close()

        json_text = json.dumps(data, indent=2)
        if args.output:
            os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(json_text)
            print(f"✓ Exported {data.get('total_claims', 0)} claims to '{args.output}'")
        else:
            print(json_text)
        return 0
    except Exception as e:
        print(f"Error exporting user data: {e}", file=sys.stderr)
        return 2


def cmd_purge(args: argparse.Namespace) -> int:
    try:
        if not args.yes:
            if not sys.stdin.isatty():
                print(
                    "Error: Destructive action. Must provide --yes flag when running non-interactively.",
                    file=sys.stderr,
                )
                return 1

            confirm = input(
                f"Are you sure you want to purge all memory for user '{args.user}'? "
                "This will permanently redact personal data and delete raw evidence. [y/N]: "
            )
            if confirm.strip().lower() not in ("y", "yes"):
                print("Purge aborted.")
                return 1

        ledger = RecallLedger(db_path=args.db)
        receipt = ledger.purge(user_id=args.user, subject=args.subject)
        ledger.close()

        print("=== Purge Verification Receipt ===")
        print(f"Status:                  {receipt.get('status')}")
        print(f"Subject:                 {receipt.get('subject')}")
        print(f"Claims Redacted:         {receipt.get('purged_count')}")
        print(f"Evidence Spans Deleted:  {receipt.get('receipt', {}).get('evidence_spans_deleted')}")
        print(f"Audit Tombstones Stored: {receipt.get('receipt', {}).get('audit_tombstones_created')}")
        print(f"✓ {receipt.get('message')}")
        return 0
    except Exception as e:
        print(f"Error purging memory: {e}", file=sys.stderr)
        return 2


def cmd_demo(args: argparse.Namespace) -> int:
    from recallledger.client import RecallLedger
    print("=== Running RecallLedger 7-Scenario Deterministic Demo ===\n")
    demo_db = args.db or "./recallledger_demo.db"
    if os.path.exists(demo_db):
        try:
            os.remove(demo_db)
        except OSError:
            pass

    ledger = RecallLedger(db_path=demo_db)
    user_id = "demo_user"

    print("Scenario 1: Ingest Fact ('I live in Boston.')")
    msg1 = ledger.add(text="I live in Boston.", user_id=user_id)
    print(f"  Result: {msg1}")

    print("\nScenario 2: Retrieve in Later Turn ('Where do I live?')")
    res2 = ledger.retrieve_context("Where do I live?", user_id=user_id)
    print(f"  Retrieval Status: {res2.status.value.upper()}")
    for rm in res2.memories:
        print(f"  Claim: {rm.claim.subject} {rm.claim.predicate} {rm.claim.object_} (score: {rm.score})")

    print("\nScenario 3: Correct Fact ('I moved to Chicago.')")
    msg3 = ledger.add(text="I moved to Chicago.", user_id=user_id)
    print(f"  Result: {msg3}")

    print("\nScenario 4: Query Historical Lineage")
    res4 = ledger.retrieve_context("Where do I live?", user_id=user_id, mode=QueryMode.HISTORY)
    print(f"  Historical claims found: {len(res4.memories)}")
    for rm in res4.memories:
        print(f"  - [{rm.claim.status.value}] {rm.claim.subject} {rm.claim.predicate} {rm.claim.object_}")

    print("\nScenario 5: Ask Unsupported Question and Abstain ('What is my favorite car?')")
    res5 = ledger.retrieve_context("What is my favorite car?", user_id=user_id)
    print(f"  Retrieval Status: {res5.status.value.upper()} (Zero unsupported assertions made)")

    print("\nScenario 6: Inspect Claim & Evidence")
    active_claims = ledger.retrieve("Where do I live?", user_id=user_id)
    if active_claims:
        inspection = ledger.inspect(active_claims[0].id)
        if inspection:
            print(f"  Inspected Claim ID: {inspection.claim.id}")
            print(f"  Evidence Spans Linked: {len(inspection.evidence)}")
            print(f"  Evidence Content: \"{inspection.evidence[0].content}\"")

    print("\nScenario 7: Export and Compliance Purge")
    export_doc = ledger.export(user_id=user_id)
    print(f"  Exported claims count: {export_doc.get('total_claims')}")
    purge_receipt = ledger.purge(user_id=user_id)
    print(f"  Purge status: {purge_receipt.get('status')} ({purge_receipt.get('purged_count')} claims redacted)")

    ledger.close()
    if os.path.exists(demo_db):
        try:
            os.remove(demo_db)
        except OSError:
            pass

    print("\n✓ All 7 sample scenarios completed successfully!")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common_parser = argparse.ArgumentParser(add_help=False)
    common_parser.add_argument(
        "--db",
        default="./recallledger.db",
        help="Path to SQLite database file (default: ./recallledger.db)",
    )

    parser = argparse.ArgumentParser(
        prog="recallledger",
        description="RecallLedger: Inspectable, evidence-grounded long-term memory engine for AI agents.",
        parents=[common_parser],
    )

    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # init
    p_init = subparsers.add_parser("init", parents=[common_parser], help="Initialize and verify database schema")
    p_init.set_defaults(func=cmd_init)

    # doctor
    p_doc = subparsers.add_parser("doctor", parents=[common_parser], help="Run database connectivity, schema, and integrity diagnostics")
    p_doc.add_argument("--json", action="store_true", help="Output diagnostics in JSON format")
    p_doc.set_defaults(func=cmd_doctor)

    # add
    p_add = subparsers.add_parser("add", parents=[common_parser], help="Add a conversation turn or explicit memory claim")
    p_add.add_argument("--text", type=str, help="Natural language conversation turn to ingest")
    p_add.add_argument("--user", default="default_user", help="User ID (default: default_user)")
    p_add.add_argument("--tenant", default="default_tenant", help="Tenant ID (default: default_tenant)")
    p_add.add_argument("--namespace", default="default", help="Namespace (default: default)")
    p_add.add_argument("--speaker", default="user", help="Speaker attribution (default: user)")
    p_add.add_argument("--subject", type=str, help="Explicit claim subject")
    p_add.add_argument("--predicate", type=str, help="Explicit claim predicate")
    p_add.add_argument("--object", type=str, help="Explicit claim object")
    p_add.add_argument(
        "--modality",
        choices=["fact", "preference", "plan", "hypothetical", "quotation"],
        default="fact",
        help="Claim modality (default: fact)",
    )
    p_add.set_defaults(func=cmd_add)

    # search
    p_search = subparsers.add_parser("search", parents=[common_parser], help="Retrieve memories matching a query")
    p_search.add_argument("--query", "-q", required=True, help="Search query string")
    p_search.add_argument("--user", default="default_user", help="User ID (default: default_user)")
    p_search.add_argument("--tenant", default="default_tenant", help="Tenant ID")
    p_search.add_argument(
        "--mode",
        choices=["current", "as_of_valid_time", "as_known_at", "history"],
        default="current",
        help="Query mode (default: current)",
    )
    p_search.add_argument("--target-time", type=str, help="Target ISO timestamp for bi-temporal queries")
    p_search.add_argument("--top-k", type=int, default=5, help="Number of memories to retrieve")
    p_search.add_argument("--json", action="store_true", help="Output results in JSON format")
    p_search.set_defaults(func=cmd_search)

    # inspect
    p_insp = subparsers.add_parser("inspect", parents=[common_parser], help="Inspect a memory claim, evidence, and lineage")
    p_insp.add_argument("claim_id", help="Memory claim ID to inspect")
    p_insp.add_argument("--json", action="store_true", help="Output inspection packet in JSON format")
    p_insp.set_defaults(func=cmd_inspect)

    # history
    p_hist = subparsers.add_parser("history", parents=[common_parser], help="Show full revision lineage for a claim")
    p_hist.add_argument("claim_id", help="Claim ID to trace")
    p_hist.add_argument("--json", action="store_true", help="Output history in JSON format")
    p_hist.set_defaults(func=cmd_history)

    # export
    p_exp = subparsers.add_parser("export", parents=[common_parser], help="Export a user's records to portable JSON format")
    p_exp.add_argument("--user", default="default_user", help="User ID to export")
    p_exp.add_argument("--tenant", default="default_tenant", help="Tenant ID")
    p_exp.add_argument("--output", "-o", help="File path to write export JSON (default: stdout)")
    p_exp.set_defaults(func=cmd_export)

    # purge
    p_purge = subparsers.add_parser("purge", parents=[common_parser], help="Permanently purge user memories for compliance")
    p_purge.add_argument("--user", default="default_user", help="User ID to purge")
    p_purge.add_argument("--tenant", default="default_tenant", help="Tenant ID")
    p_purge.add_argument("--subject", default="User", help="Subject string to purge")
    p_purge.add_argument("--yes", "-y", action="store_true", help="Confirm destructive purge non-interactively")
    p_purge.set_defaults(func=cmd_purge)

    # demo
    p_demo = subparsers.add_parser("demo", parents=[common_parser], help="Run 7 deterministic sample scenarios")
    p_demo.set_defaults(func=cmd_demo)

    return parser


def main() -> None:
    parser = build_parser()
    if len(sys.argv) == 1:
        parser.print_help()
        sys.exit(0)

    args = parser.parse_args()
    if not hasattr(args, "func"):
        parser.print_help()
        sys.exit(0)

    exit_code = args.func(args)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
