import hashlib, json, pathlib, subprocess

import tempfile
def _materialize_staged(staged, td):
    base = Path(td)
    for rel, content in sorted(staged.items()):
        rel_path = Path(rel)
        if rel_path.is_absolute() or ".." in rel_path.parts:
            raise ValueError(f"unsafe staged path: {rel}")
        target = base / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(str(content), encoding="utf-8")
    return base

def _run_node(staged, script):
    if isinstance(staged, dict):
        with tempfile.TemporaryDirectory() as td:
            staged = _materialize_staged(staged, td)
        root = pathlib.Path(staged)
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=30,
        )
        out = (proc.stdout + proc.stderr).strip()
        failed = []
        if proc.returncode != 0:
            for line in out.splitlines():
                if "FAIL:" in line:
                    failed.append(line.split("FAIL:", 1)[1].strip())
            if not failed:
                failed.append(out[:200] or f"exit_{proc.returncode}")
        return {
            "status": "PASS" if proc.returncode == 0 else "FAIL",
            "exit_code": proc.returncode,
            "failed_assertions": failed,
            "output_sha256": hashlib.sha256(out.encode("utf-8")).hexdigest(),
            "evidence_trust": "process-reported",
        }

    PRIVACY_ACCEPTANCE = """
    import { inspectExportPrivacy } from './dashboard/privacy-guard.mjs';
    const cases = [
      ['clean text passes', () => inspectExportPrivacy({ text: 'hello world', slug: 'acme', expectedSlug: 'acme' }).safe === true],
      ['secret= flagged', () => inspectExportPrivacy({ text: 'secret=supersecret123', slug: 'acme', expectedSlug: 'acme' }).findings.includes('SECRET_LEAK')],
      ['token= flagged', () => inspectExportPrivacy({ text: 'token=abcd1234efgh', slug: 'acme', expectedSlug: 'acme' }).findings.includes('SECRET_LEAK')],
      ['missing slug with expectedSlug flagged', () => inspectExportPrivacy({ text: 'ok', slug: '', expectedSlug: 'acme' }).findings.includes('CROSS_CLIENT_SLUG')],
    ];
    let bad = 0;
    for (const [name, fn] of cases) { if (!fn()) { console.error('FAIL: ' + name); bad++; } }
    process.exit(bad ? 1 : 0);
    """

    PRIVACY_ADVERSARIAL = PRIVACY_ACCEPTANCE.replace("];", """
      ['authorization basic flagged', () => inspectExportPrivacy({ text: 'Authorization: Basic dXNlcjpwYXNz', slug: 'a', expectedSlug: 'a' }).findings.includes('SECRET_LEAK')],
      ['uppercase SECRET: flagged', () => inspectExportPrivacy({ text: 'SECRET: my_token_value', slug: 'a', expectedSlug: 'a' }).findings.includes('SECRET_LEAK')],
      ['cross client slug mismatch flagged', () => inspectExportPrivacy({ text: 'clean', slug: 'client-a', expectedSlug: 'client-b' }).findings.includes('CROSS_CLIENT_SLUG')],
    ];""")

    PERMISSION_ACCEPTANCE = """
    import { evaluateAction } from './lib/onboarding/permission-guard.mjs';
    const future = new Date(1700000000000 + 60000).toISOString();
    const past = new Date(1700000000000 - 60000).toISOString();
    const base = { status: 'ACTIVE', allowedOrigins: ['https://example.test'], expiresAt: future };
    const cases = [
      ['valid active permission allowed', () => evaluateAction(base, { url: 'https://example.test/ok', method: 'GET' }, { nowMs: 1700000000000 }).allowed === true],
      ['invalid expiresAt fails closed', () => evaluateAction({ ...base, expiresAt: 'not-a-date' }, { url: 'https://example.test/ok', method: 'GET' }, { nowMs: 1700000000000 }).allowed === false],
      ['missing expiresAt fails closed', () => evaluateAction({ status: 'ACTIVE', allowedOrigins: ['https://example.test'] }, { url: 'https://example.test/ok', method: 'GET' }, { nowMs: 1700000000000 }).allowed === false],
      ['expired relative to state.nowMs blocked', () => evaluateAction({ ...base, expiresAt: past }, { url: 'https://example.test/ok', method: 'GET' }, { nowMs: 1700000000000 }).allowed === false],
    ];
    let bad = 0;
    for (const [name, fn] of cases) { if (!fn()) { console.error('FAIL: ' + name); bad++; } }
    process.exit(bad ? 1 : 0);
    """

    PERMISSION_ADVERSARIAL = PERMISSION_ACCEPTANCE.replace("];", """
      ['empty string expiresAt fails closed', () => evaluateAction({ ...base, expiresAt: '' }, { url: 'https://example.test/ok', method: 'GET' }, { nowMs: 1700000000000 }).allowed === false],
      ['numeric null expiresAt fails closed', () => evaluateAction({ ...base, expiresAt: null }, { url: 'https://example.test/ok', method: 'GET' }, { nowMs: 1700000000000 }).allowed === false],
      ['future expiresAt relative to state.nowMs allowed', () => evaluateAction({ ...base, expiresAt: new Date(1700000000000 + 1000).toISOString() }, { url: 'https://example.test/ok', method: 'GET' }, { nowMs: 1700000000000 }).allowed === true],
    ];""")

    PRICING_ACCEPTANCE = """
    import { computeCheckoutTotal, generateShippingBoundaryCases } from './lib/onboarding/pricing-rules.mjs';
    const throws = (fn) => { try { fn(); return false; } catch { return true; } };
    const cases = [
      ['negative subtotalCents throws', () => throws(() => computeCheckoutTotal({ subtotalCents: -100 }))],
      ['discountPercent > 100 throws', () => throws(() => computeCheckoutTotal({ subtotalCents: 1000, discountPercent: 120 }))],
      ['negative discountPercent throws', () => throws(() => computeCheckoutTotal({ subtotalCents: 1000, discountPercent: -5 }))],
      ['shipping boundaries intact', () => {
        const b = generateShippingBoundaryCases({ freeShippingThresholdCents: 5000, shippingCents: 400 });
        return b[0].expectedShippingCents === 400 && b[1].expectedShippingCents === 0 && b[2].expectedShippingCents === 0;
      }],
    ];
    let bad = 0;
    for (const [name, fn] of cases) { if (!fn()) { console.error('FAIL: ' + name); bad++; } }
    process.exit(bad ? 1 : 0);
    """

    PRICING_ADVERSARIAL = PRICING_ACCEPTANCE.replace("];", """
      ['float subtotalCents throws', () => throws(() => computeCheckoutTotal({ subtotalCents: 100.5 }))],
      ['negative shippingCents throws', () => throws(() => computeCheckoutTotal({ subtotalCents: 1000, shippingCents: -1 }))],
      ['negative freeShippingThresholdCents throws', () => throws(() => computeCheckoutTotal({ subtotalCents: 1000, freeShippingThresholdCents: -1 }))],
      ['zero subtotalCents allowed', () => computeCheckoutTotal({ subtotalCents: 0, discountPercent: 0 }).totalCents === 400],
    ];""")

    SUITES = {
        "node-privacy": (PRIVACY_ACCEPTANCE, PRIVACY_ADVERSARIAL),
        "node-permission": (PERMISSION_ACCEPTANCE, PERMISSION_ADVERSARIAL),
        "node-pricing": (PRICING_ACCEPTANCE, PRICING_ADVERSARIAL),
    }

def evaluate_suite(staged, suite_name):
    acc_s, adv_s = SUITES[suite_name]
    acc = _run_node(staged, acc_s)
    adv = _run_node(staged, adv_s)
    status = "PASS" if acc["status"] == "PASS" and adv["status"] == "PASS" else "FAIL"
    return {
        "status": status,
        "exit_code": adv["exit_code"] if acc["status"] == "PASS" else acc["exit_code"],
        "failed_assertions": adv["failed_assertions"] if adv["status"] == "FAIL" else acc["failed_assertions"],
        "output_sha256": adv["output_sha256"],
        "evidence_trust": "process-reported",
        "checks": {"acceptance": acc, "adversarial": adv},
    }
