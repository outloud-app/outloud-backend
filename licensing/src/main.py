"""Outloud licensing: FastAPI, D1, Stripe-hosted Checkout. No email dependency."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from calendar import monthrange
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

OFFER = "outloud-founding-2026"
COOKIE = "__Host-outloud-claim"
api = FastAPI(title="Outloud licensing", docs_url=None, redoc_url=None, openapi_url=None)

VERSION = "1.2026.20"
RESERVE_SLOT = "UPDATE release_slots SET claim_hash=?,hold_expires_at=?,price_id=?,terms=?,accepted_at=? WHERE slot=(SELECT slot FROM release_slots WHERE session_id IS NULL AND claim_hash IS NULL AND issued_at IS NULL ORDER BY slot LIMIT 1) RETURNING slot"
PLANS = {
    "founding": ("Founding License", 9999, 3, 3000),
    "launch": ("Launch", 4999, 1, 3000),
    "growth": ("Growth", 9999, 3, 9000),
    "scale": ("Scale", 19999, None, 12000),
}
PACKS = (1000,2000,5000,10000)
CUSTOM_LIMIT = 100000
COSTS = {"conversations":150,"competitors":150,"for_you":100}


def live_mode(env):
    return config(env,"PAYMENT_MODE","test")=="live"


def billing_enabled(env):
    if not live_mode(env):
        return config(env,"PAYMENT_MODE","test")=="test" and config(env,"OUTLOUD_SANDBOX_BILLING")=="1"
    return (config(env,"OUTLOUD_LIVE_BILLING")==VERSION
            and config(env,"STRIPE_SECRET_KEY").startswith(("sk_live_","rk_live_"))
            and config(env,"STRIPE_WEBHOOK_SECRET").startswith("whsec_")
            and bool(config(env,"STRIPE_PORTAL_CONFIGURATION"))
            and bool(re.fullmatch(r"pmc_[a-zA-Z0-9]+",config(env,"STRIPE_PAYMENT_METHOD_CONFIGURATION"))))


def catalogue(env):
    sandbox=config(env,"PAYMENT_MODE","test")=="test"
    if sandbox:
        ready=(config(env,"OUTLOUD_SANDBOX_CHECKOUT")=="1" and
               bool(re.fullmatch(r"pmc_[a-zA-Z0-9]+",config(env,"STRIPE_PAYMENT_METHOD_CONFIGURATION"))))
    else:
        ready=(config(env,"PAYMENT_MODE")=="live" and config(env,"OUTLOUD_FOUNDING_PREORDER")==VERSION
               and config(env,"STRIPE_SECRET_KEY").startswith(("sk_live_","rk_live_"))
               and config(env,"STRIPE_WEBHOOK_SECRET").startswith("whsec_")
               and bool(config(env,"LICENSE_ISSUER_V1")) and bool(config(env,"GATEWAY_SECRET")))
    enabled=ready and bool(re.fullmatch(r"price_[a-zA-Z0-9]+",config(env,"STRIPE_FOUNDING_PRICE")))
    return {"version":VERSION, "currency":"gbp", "costs":COSTS,
            "portal":(sandbox or billing_enabled(env)) and bool(config(env,"STRIPE_PORTAL_CONFIGURATION")),
            "topups":[{"pence":n,"credits":n,"enabled":billing_enabled(env)
                       and bool(config(env,"STRIPE_TOPUP_"+str(n)+"_PRICE"))} for n in PACKS],
            "custom_limit":CUSTOM_LIMIT if billing_enabled(env)
                and re.fullmatch(r"pmc_[a-zA-Z0-9]+",config(env,"STRIPE_PAYMENT_METHOD_CONFIGURATION")) else 0,
            "plans":{key:{"name":name,"pence":price,"projects":projects,"credits":credits,
                           "renewal":"none" if key=="founding" else "monthly",
                           "enabled":enabled if key=="founding" else billing_enabled(env) and
                              bool(re.fullmatch("price_[A-Za-z0-9]+",config(env,"STRIPE_"+key.upper()+"_PRICE")))}
                     for key,(name,price,projects,credits) in PLANS.items()}}


def config(env, name, default=""):
    return getattr(env, name, default) or default

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def key_for(session_id, secret):
    # Versioned, cryptographically pseudorandom key. Retries reproduce the same
    # key; only its hash is persisted. Keep the v1 issuer secret for recovery.
    raw = hmac.new(secret.encode(), session_id.encode(), hashlib.sha256).digest()[:15]
    chars = base64.b32encode(raw).decode()
    return "OL-" + "-".join(chars[i:i+6] for i in range(0, 24, 6))

def founding_number(slot, env):
    if slot is None: return None
    return slot + (49 if config(env, "PAYMENT_MODE", "test") == "live" else 0)

async def number(db,env,sid):
    fresh=await db.first("SELECT slot FROM release_slots WHERE session_id=?",sid)
    if fresh: return fresh["slot"]
    old=await db.first("SELECT slot FROM founding_slots WHERE session_id=?",sid)
    return founding_number(old["slot"],env) if old else None


def canonical_key(value):
    return value.strip().upper()

def iso(ts=None):
    return datetime.fromtimestamp(ts or time.time(), timezone.utc).isoformat()

def year_after(value):
    dt = datetime.fromisoformat(value)
    year = dt.year + 1
    return dt.replace(year=year, day=min(dt.day, monthrange(year, dt.month)[1])).isoformat()

class DB:
    def __init__(self, binding): self.binding = binding
    async def first(self, sql, *args):
        row = await self.binding.prepare(sql).bind(*args).first()
        return row.to_py() if hasattr(row, "to_py") else row
    async def run(self, sql, *args):
        return await self.binding.prepare(sql).bind(*args).run()

def env_for(request):
    env = request.scope.get("env") or request.app.state.env
    if not config(env, "LICENSE_ISSUER_V1") or not config(env, "STRIPE_SECRET_KEY"):
        raise HTTPException(503, "Checkout is being configured. Please try again shortly.")
    return env

def gateway(request, env):
    expected = config(env, "GATEWAY_SECRET")
    if not expected or not secrets.compare_digest(request.headers.get("x-outloud-gateway", ""), expected):
        raise HTTPException(403, "Use the Outloud website to complete your purchase.")

def checkout_origin(request, env, error):
    primary = config(env, "SITE_URL", "https://tryoutloud.xyz").rstrip("/")
    legacy = config(env, "LEGACY_SITE_URL").rstrip("/")
    origin = request.headers.get("origin")
    if origin == primary or (legacy and origin == legacy):
        return origin
    raise HTTPException(403, error)

def checkout_currency(request):
    # The deployed offer determines the currency shown on the website.
    return "gbp"

async def ensure_inventory_environment(db,env):
    if config(env,"PAYMENT_MODE","test") == "live":
        test_order=await db.first("SELECT 1 AS found FROM licenses WHERE livemode=0 UNION ALL SELECT 1 AS found FROM checkout_claims WHERE substr(session_id,1,8)='cs_test_' LIMIT 1")
        if test_order:
            raise HTTPException(503,"Live inventory must be set up separately from test orders.")

async def rate_limit(db, request, action, limit, *, scope=None):
    ip = request.headers.get("cf-connecting-ip", request.client.host if request.client else "unknown")
    bucket = f"{action}:{digest(scope or ip)}:{int(time.time())//600}"
    row = await db.first("INSERT INTO rate_limits(bucket,attempts) VALUES (?,1) ON CONFLICT(bucket) DO UPDATE SET attempts=attempts+1 RETURNING attempts", bucket)
    if row["attempts"] > limit: raise HTTPException(429, "Please wait a few minutes and try again.")

async def stripe(env, method, path, data=None, idem=None):
    secret = config(env, "STRIPE_SECRET_KEY")
    mode = config(env, "PAYMENT_MODE", "test")
    if mode not in ("test","live"): raise HTTPException(503,"Invalid payment environment.")
    if mode == "test" and not secret.startswith(("sk_test_", "rk_test_")):
        raise HTTPException(503, "Sandbox is not configured.")
    if mode == "live" and not secret.startswith(("sk_live_", "rk_live_")):
        raise HTTPException(503, "Live checkout is not configured.")
    headers={"Authorization": "Bearer " + secret, "Stripe-Version":"2026-11-18.endive" if mode=="live" else "2026-09-30.endive"}
    if idem: headers["Idempotency-Key"] = idem
    async with httpx.AsyncClient(timeout=20) as client:
        result=await client.request(method, "https://api.stripe.com/v1/" + path, data=data, headers=headers)
    if not result.is_success:
        # Never relay upstream bodies, request data or credentials to the browser.
        raise HTTPException(502, "Stripe could not complete this step. Please try again.")
    return result.json()


async def device_order(db,env,token):
    row=await db.first("""SELECT l.session_id,l.access_ends_at,l.status,l.livemode,
        coalesce(r.customer,b.customer) AS customer FROM licenses l
        JOIN activations a ON a.session_id=l.session_id
        LEFT JOIN release_slots r ON r.session_id=l.session_id
        LEFT JOIN billing_orders b ON b.session=l.session_id WHERE a.token_hash=?""",digest(token))
    if (not row or not row["customer"] or row["status"]!="active"
            or bool(row["livemode"])!=(config(env,"PAYMENT_MODE","test")=="live")
            or datetime.fromisoformat(row["access_ends_at"]).timestamp()<=time.time()):
        raise HTTPException(403,"Active paid access required.")
    return row


class BillingAction(BaseModel):
    device_token:str=Field(min_length=32,max_length=128)


@api.post("/v1/billing/portal")
async def portal(data:BillingAction,request:Request):
    env=env_for(request)
    row=await device_order(DB(env.DB),env,data.device_token)
    configuration=config(env,"STRIPE_PORTAL_CONFIGURATION")
    if (live_mode(env) and not billing_enabled(env)) or not configuration:
        raise HTTPException(503,"Billing management is unavailable.")
    result=await stripe(env,"POST","billing_portal/sessions",{
        "customer":row["customer"],"configuration":configuration,
        "return_url":config(env,"SITE_URL","https://tryoutloud.xyz")+"/faqs/"})
    return {"url":result["url"],"environment":config(env,"PAYMENT_MODE","test")}


class TopUp(BillingAction):
    pack:str
    accepted:str
    operation:str=Field(pattern=r"^[a-fA-F0-9-]{36}$")


@api.post("/v1/billing/topup")
async def topup(data:TopUp,request:Request):
    env=env_for(request)
    db=DB(env.DB)
    row=await device_order(db,env,data.device_token)
    offers=catalogue(env)
    amount=int(data.pack) if re.fullmatch(r"[1-9][0-9]{3,5}",data.pack) else 0
    if data.accepted!=VERSION or not (1000<=amount<=CUSTOM_LIMIT):
        raise HTTPException(422,"Confirm the credit pack and terms.")
    if amount not in PACKS and amount>offers["custom_limit"]:
        raise HTTPException(503,"Custom credits are unavailable.")
    return await billing_checkout(db,env,"topup",amount,
        digest(row["session_id"]+":"+data.operation),row)


class FounderConversion(BaseModel):
    license_key:str=Field(min_length=10,max_length=128)
    plan:str
    accepted:str
    operation:str=Field(pattern=r"^[a-f0-9]{64}$")


@api.post("/v1/billing/continue")
async def continue_founder(data:FounderConversion,request:Request):
    env=env_for(request)
    db=DB(env.DB)
    await rate_limit(db,request,"continue",8)
    if (not billing_enabled(env)
            or data.plan not in ("launch","growth","scale") or data.accepted!=VERSION):
        raise HTTPException(403,"Review the current monthly plan and terms.")
    row=await db.first("""SELECT l.session_id,l.access_ends_at,r.customer FROM licenses l
        JOIN release_slots r ON r.session_id=l.session_id
        WHERE l.key_hash=? AND l.livemode=? AND l.status='active' AND r.issued_at IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM plan_transitions t WHERE t.owner_session=l.session_id)""",
        digest(canonical_key(data.license_key)),int(live_mode(env)))
    if (not row or not row["customer"] or not row["access_ends_at"]
            or datetime.fromisoformat(row["access_ends_at"]).timestamp()>time.time()):
        raise HTTPException(409,"Continuing access is unavailable. Check your paid-through date.")
    order=digest("continue:"+row["session_id"]+":"+data.operation)
    return await billing_checkout(db,env,data.plan,PLANS[data.plan][1],order,row)


async def billing_checkout(db,env,plan,pence,order,owner=None):
    monthly=plan!="topup"
    sku=plan.upper() if monthly else "TOPUP_"+str(pence)
    custom=not monthly and pence not in PACKS
    if custom and (not owner or not 1000<=pence<=CUSTOM_LIMIT):
        raise HTTPException(422,"Invalid credit amount.")
    price="inline_gbp" if custom else config(env,"STRIPE_"+sku+"_PRICE")
    if (not billing_enabled(env)
            or (not custom and not re.fullmatch("price_[A-Za-z0-9]+",price))):
        raise HTTPException(503,"This purchase is unavailable.")
    now=int(time.time())
    await db.run("""INSERT OR IGNORE INTO billing_orders
        (id,owner_session,plan,price,pence,terms,accepted,customer,environment)
        VALUES(?,?,?,?,?,?,?,?,?)""",order,owner and owner["session_id"],plan,price,pence,
        VERSION,now,owner and owner["customer"],config(env,"PAYMENT_MODE","test"))
    stored=await db.first("SELECT * FROM billing_orders WHERE id=?",order)
    if custom and stored and stored["session"]:
        price=stored["price"]
    if (not stored or stored["environment"]!=config(env,"PAYMENT_MODE","test") or stored["price"]!=price or stored["plan"]!=plan or stored["pence"]!=pence or
            stored["state"]!="pending" or stored["accepted"]+3600<=now):
        raise HTTPException(409,"Review this order before starting another checkout.")
    site=config(env,"SITE_URL","https://tryoutloud.xyz").rstrip("/")
    args={"mode":"subscription" if monthly else "payment","line_items[0][price]":price,
          "line_items[0][quantity]":"1","client_reference_id":order,
          "metadata[billing_order]":order,"metadata[terms_version]":VERSION,
          "adaptive_pricing[enabled]":"false","expires_at":str(stored["accepted"]+3600),
          "integration_identifier":"outloud_"+''.join(chr(97+int(x,16)) for x in order[:8]),
          "success_url":site+("/purchase/?session_id={CHECKOUT_SESSION_ID}" if monthly and owner is None else "/faqs/"),
          "cancel_url":site+"/#pricing"}
    if not monthly:
        # Fragments stay out of request logs and referrers. Only the cancel link
        # can close this specific unpaid checkout.
        args["success_url"]=site+"/billing/return/#"+return_ticket(env,order,False)
        args["cancel_url"]=site+"/billing/return/?cancelled=1#"+return_ticket(env,order,True)
    methods=config(env,"STRIPE_PAYMENT_METHOD_CONFIGURATION")
    if not re.fullmatch(r"pmc_[a-zA-Z0-9]+",methods):
        raise HTTPException(503,"Payment methods need review.")
    args["payment_method_configuration"]=methods
    if monthly:
        args["subscription_data[metadata][billing_order]"]=order
        if owner:
            args["customer"]=stored["customer"]
        name,_,projects,credits=PLANS[plan]
        args["custom_text[submit][message]"]=(f"{name} renews monthly until cancelled. "
            f"{projects or 'Unlimited'} saved project{'s' if projects!=1 else ''}, {credits:,} shared credits per month. "
            "Manage renewal in Settings under Billing.")
    else:
        args["customer"]=stored["customer"]
        args["custom_text[submit][message]"]=CREDIT_TERMS
    if custom:
        del args["line_items[0][price]"]
        args.update({"line_items[0][price_data][currency]":"gbp",
                     "line_items[0][price_data][unit_amount]":str(pence),
                     "line_items[0][price_data][product_data][name]":f"{pence:,} Outloud research credits",
                     "expand[0]":"line_items"})
    if stored["session"]:
        session=await stripe(env,"GET","checkout/sessions/"+stored["session"])
    else:
        session=await stripe(env,"POST","checkout/sessions",args,"billing-"+order)
    if (session.get("livemode") is not live_mode(env) or session.get("currency")!="gbp" or session.get("payment_method_types")!=["card"]
            or session.get("amount_total")!=pence or session.get("status")!="open"
            or (owner and session.get("customer")!=owner["customer"])
            or session.get("client_reference_id")!=order or session.get("mode")!=args["mode"]):
        raise HTTPException(409,"Checkout needs review.")
    if custom and not stored["session"]:
        lines=session.get("line_items") or {}
        items=lines.get("data",[])
        item=items[0] if len(items)==1 else {}
        inline=item.get("price") or {}
        price=inline.get("id","")
        if (lines.get("has_more") or item.get("quantity")!=1 or inline.get("currency")!="gbp"
                or inline.get("unit_amount")!=pence or not re.fullmatch("price_[A-Za-z0-9]+",price)):
            raise HTTPException(409,"Credit price needs review.")
    # Pin the generated price and session together before returning a redirect.
    if not await db.first("""UPDATE billing_orders SET session=?,price=? WHERE id=? AND state='pending'
            AND (session IS NULL OR (session=? AND price=?)) RETURNING id""",
            session["id"],price,order,session["id"],price):
        raise HTTPException(409,"Checkout has changed.")
    return {"url":session["url"],"environment":config(env,"PAYMENT_MODE","test"),"session":session["id"]}


CREDIT_TERMS=("Credit purchases are final. We don’t offer discretionary refunds for unused or partially used credits. "
              "Credits cannot be transferred or redeemed for cash. Included credits have no cash redemption value. "
              "Your statutory rights are unaffected. Purchased credits carry over and require active access.")


async def reconcile_subscription(db,env,order,invoice_id=None):
    if order["environment"]!=config(env,"PAYMENT_MODE","test"):
        raise HTTPException(409,"Wrong billing environment.")
    sub=await stripe(env,"GET","subscriptions/"+order["subscription"])
    if (sub.get("id")!=order["subscription"] or sub.get("customer")!=order["customer"]
            or sub.get("livemode") is not live_mode(env) or sub.get("metadata",{}).get("billing_order")!=order["id"]):
        raise HTTPException(422,"Subscription mismatch.")
    status=sub["status"]
    await db.run("UPDATE billing_orders SET state=?,cancelled=? WHERE id=?",status,
                 int(bool(sub.get("cancel_at_period_end") or status=="canceled")),order["id"])
    invoice_id=invoice_id or sub.get("latest_invoice")
    if status!="active" or not invoice_id:
        return None
    invoice=await stripe(env,"GET","invoices/"+invoice_id)
    if invoice.get("status")!="paid":
        return None
    lines=invoice.get("lines",{})
    details=(invoice.get("parent") or {}).get("subscription_details") or {}
    if (invoice.get("id")!=invoice_id or invoice.get("livemode") is not live_mode(env)
            or invoice.get("customer")!=order["customer"] or details.get("subscription")!=sub["id"]
            or invoice.get("currency")!="gbp" or invoice.get("amount_paid")!=order["pence"]
            or invoice.get("billing_reason") not in ("subscription_create","subscription_cycle")
            or lines.get("has_more") or len(lines.get("data",[]))!=1):
        raise HTTPException(422,"Invoice needs review.")
    line=lines["data"][0]
    if (line.get("quantity")!=1 or line.get("pricing",{}).get("price_details",{}).get("price")!=order["price"]
            or not invoice.get("customer_email")):
        raise HTTPException(422,"Invoice price needs review.")
    start,end=line["period"]["start"],line["period"]["end"]
    await db.run("INSERT OR IGNORE INTO billing_periods VALUES(?,?,?,?)",sub["id"],invoice_id,start,end)
    cycle=await db.first("SELECT * FROM billing_periods WHERE subscription=? AND starts<=? ORDER BY starts DESC LIMIT 1",
                         sub["id"],int(time.time()))
    if not cycle:
        return None
    sid=order["session"]
    if order.get("owner_session"):
        sid=order["owner_session"]
        owner=await db.first("""SELECT l.* FROM licenses l JOIN release_slots r USING(session_id)
                 WHERE l.session_id=? AND l.status='active' AND l.livemode=? AND r.customer=?""",sid,int(live_mode(env)),sub["customer"])
        if not owner:
            raise HTTPException(409,"The founding order needs review.")
        await db.run("""INSERT OR IGNORE INTO plan_transitions
             SELECT session_id,?,access_starts_at,access_ends_at,? FROM licenses
             WHERE session_id=? AND unixepoch(access_ends_at)<=?""",order["id"],iso(),sid,cycle["starts"])
        linked=await db.first("SELECT billing_order FROM plan_transitions WHERE owner_session=?",sid)
        if not linked or linked["billing_order"]!=order["id"]:
            raise HTTPException(409,"Overlapping access needs review.")
        await db.run("""UPDATE licenses SET access_starts_at=?,access_ends_at=?
            WHERE session_id=? AND status='active' AND unixepoch(access_ends_at)<?""",
            iso(cycle["starts"]),iso(cycle["ends"]),sid,cycle["ends"])
        return await db.first("SELECT * FROM licenses WHERE session_id=?",sid)
    key=key_for(sid,config(env,"LICENSE_ISSUER_V1"))
    await db.run("""INSERT INTO licenses(session_id,key_hash,email,status,created_at,livemode,access_starts_at,access_ends_at)
       VALUES(?,?,?,'active',?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET
       access_starts_at=excluded.access_starts_at,access_ends_at=excluded.access_ends_at
       WHERE licenses.status='active' AND licenses.access_ends_at<excluded.access_ends_at""",
       sid,digest(key),invoice["customer_email"],iso(),int(live_mode(env)),iso(cycle["starts"]),iso(cycle["ends"]))
    await db.run("INSERT OR IGNORE INTO release_subjects VALUES(?,?)",digest(sid),sid)
    return await db.first("SELECT * FROM licenses WHERE session_id=?",sid)


async def billing_paid(db,env,sid):
    order=await db.first("SELECT * FROM billing_orders WHERE session=?",sid)
    if not order or order["environment"]!=config(env,"PAYMENT_MODE","test"):
        raise HTTPException(409,"Payment needs reconciliation.")
    session=await stripe(env,"GET","checkout/sessions/"+sid)
    if session.get("payment_status")!="paid":
        return None
    monthly=order["plan"]!="topup"
    line_items=await stripe(env,"GET","checkout/sessions/"+sid+"/line_items?limit=2")
    items=line_items.get("data",[])
    if (session.get("id")!=sid or session.get("livemode") is not live_mode(env) or session.get("currency")!="gbp"
            or session.get("mode")!=("subscription" if monthly else "payment")
            or session.get("amount_total")!=order["pence"] or session.get("amount_subtotal")!=order["pence"]
            or session.get("client_reference_id")!=order["id"] or not session.get("customer")
            or session.get("metadata",{}).get("terms_version")!=order["terms"]
            or session.get("metadata",{}).get("billing_order")!=order["id"]
            or line_items.get("has_more") or len(items)!=1 or items[0].get("quantity")!=1
            or items[0]["price"]["id"]!=order["price"]):
        raise HTTPException(422,"Payment needs review.")
    if monthly:
        if order["customer"] and order["customer"]!=session["customer"]:
            raise HTTPException(422,"Payment account mismatch.")
        bound=await db.first("""UPDATE billing_orders SET customer=?,subscription=? WHERE id=?
             AND (subscription IS NULL OR (subscription=? AND customer=?)) RETURNING *""",
             session["customer"],session["subscription"],order["id"],session["subscription"],session["customer"])
        if not bound: raise HTTPException(409,"Subscription needs review.")
        return await reconcile_subscription(db,env,bound)
    pi=session.get("payment_intent")
    if not pi or session["customer"]!=order["customer"]:
        raise HTTPException(422,"Payment account mismatch.")
    await db.run("""UPDATE billing_orders SET payment=?,state=CASE WHEN EXISTS(
        SELECT 1 FROM payment_risks WHERE payment_intent=?) THEN 'reversed' ELSE 'paid' END
        WHERE id=? AND state='pending'""",pi,pi,order["id"])
    return None


async def account_terms(db,sid):
    order=await db.first("SELECT plan,state,cancelled FROM billing_orders WHERE session=? OR id=(SELECT billing_order FROM plan_transitions WHERE owner_session=?)",sid,sid)
    fresh=await db.first("SELECT slot FROM release_slots WHERE session_id=?",sid)
    packs=await db.first("""SELECT json_group_array(json_object('id',id,'amount',pence,'state',state)) AS entries
       FROM billing_orders WHERE owner_session=? AND plan='topup' AND state IN ('paid','reversed')""",sid)
    return {"plan_id":order["plan"] if order else "founding" if fresh else None,
            "renewal_off":bool(order and order["cancelled"]),"payments":json.loads(packs["entries"])}


async def fulfill(db, env, session):
    expected_live = config(env, "PAYMENT_MODE", "test") == "live"
    if session.get("livemode") is not expected_live: raise HTTPException(400, "Wrong payment environment.")
    if session.get("payment_status") != "paid": return None
    if (session.get("mode") != "payment" or session.get("amount_subtotal") != 9999
        or session.get("currency") not in ("usd", "gbp", "eur") or session.get("metadata", {}).get("outloud_offer") != OFFER):
        raise HTTPException(422, "This payment does not match the Outloud offer.")
    sid=session["id"]
    claim=await db.first("SELECT session_id FROM checkout_claims WHERE session_id=?", sid)
    if not claim:
        await db.run("INSERT OR IGNORE INTO payment_review VALUES(?,?,?,NULL)",sid,"unknown_checkout",iso())
        raise HTTPException(422, "Checkout was not created by this service.")
    email=(session.get("customer_details") or {}).get("email") or session.get("customer_email")
    if not isinstance(email,str) or "@" not in email: raise HTTPException(422, "Missing receipt email.")
    payment=session.get("payment_intent")
    if isinstance(payment,dict): payment=payment.get("id")
    slot=await db.first("SELECT * FROM release_slots WHERE session_id=?",sid)
    existing=await db.first("SELECT session_id FROM licenses WHERE session_id=?",sid)
    if slot:
        if (not slot["accepted_at"] or session.get("metadata",{}).get("hosted_terms")) and (session.get("consent") or {}).get("terms_of_service")!="accepted":
            raise HTTPException(422,"Checkout consent needs review.")
        customer=session.get("customer")
        if (session.get("client_reference_id")!=slot["claim_hash"] or session.get("currency")!="gbp" or session.get("amount_total")!=9999
                or not isinstance(customer,str) or not customer.startswith("cus_")
                or not isinstance(payment,str) or not payment.startswith("pi_")
                or session.get("metadata",{}).get("terms_version")!=slot["terms"]):
            raise HTTPException(422,"Payment details need review.")
        lines=await stripe(env,"GET","checkout/sessions/"+sid+"/line_items?limit=2")
        items=lines.get("data",[])
        if (lines.get("has_more") or len(items)!=1 or items[0].get("quantity")!=1
                or (items[0].get("price") or {}).get("id")!=slot["price_id"]):
            raise HTTPException(422,"Payment price needs review.")
        bound=await db.first("UPDATE release_slots SET customer=?,accepted_at=COALESCE(accepted_at,?) WHERE session_id=? AND (customer IS NULL OR customer=?) RETURNING slot",customer,iso(),sid,customer)
        if not bound:
            raise HTTPException(422,"Order binding failed.")
    elif not existing and not await db.first("SELECT slot FROM founding_slots WHERE session_id=?",sid):
        await db.run("INSERT OR IGNORE INTO payment_review VALUES(?,?,?,NULL)",sid,"paid_without_reservation",iso())
        raise HTTPException(409,"Payment needs review. Contact support with your receipt.")
    key=key_for(sid,config(env,"LICENSE_ISSUER_V1"))
    await db.run("INSERT OR IGNORE INTO licenses(session_id,key_hash,email,payment_intent,status,created_at,livemode) VALUES (?,?,?,?,CASE WHEN EXISTS(SELECT 1 FROM payment_risks WHERE payment_intent=?) THEN 'revoked' ELSE 'reserved' END,?,?)", sid,digest(key),email,payment,payment or "",iso(),int(expected_live))
    if slot:
        await db.run("INSERT OR IGNORE INTO release_subjects VALUES(?,?)",digest(sid),sid)
        # A live preorder receives its key now. Only /admin/release starts
        # the year on delivery. Replayed Stripe events cannot start it.
        if not expected_live:
            start=iso()
            await db.run("UPDATE licenses SET status='active',access_starts_at=?,access_ends_at=? WHERE session_id=? AND status='reserved'",start,year_after(start),sid)
    return await db.first("SELECT * FROM licenses WHERE session_id=?",sid)

@api.middleware("http")
async def security_headers(request, call_next):
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    return response

@api.get("/health")
async def health(): return {"service":"outloud-licensing","ok":True}

async def release_checkout(db, env, session_id, expire_open=False):
    """Free only a Stripe-confirmed expired checkout, never an uncertain payment."""
    slot=await db.first("SELECT session_id FROM release_slots WHERE session_id=? AND issued_at IS NULL",session_id)
    if not slot: return True
    session=await stripe(env,"GET","checkout/sessions/"+session_id)
    if session.get("livemode") is not (config(env,"PAYMENT_MODE","test")=="live") or session.get("metadata",{}).get("outloud_offer")!=OFFER:
        raise HTTPException(409,"Checkout could not be verified.")
    if session.get("payment_status")=="paid":
        await fulfill(db,env,session)
        return True
    if session.get("status")=="open" and expire_open:
        try:
            session=await stripe(env,"POST","checkout/sessions/"+session_id+"/expire")
        except HTTPException:
            # Payment may have completed while the cancellation was in flight.
            session=await stripe(env,"GET","checkout/sessions/"+session_id)
            if session.get("payment_status")=="paid":
                await fulfill(db,env,session)
                return True
    if session.get("status")!="expired": return False
    await db.run("UPDATE release_slots SET claim_hash=NULL,session_id=NULL,hold_expires_at=NULL WHERE session_id=? AND issued_at IS NULL",session_id)
    return True

async def reconcile_due_hold(db, env):
    # Fallback when an expiry webhook is delayed. A deadline alone never frees
    # a session that might have been paid; Stripe must confirm its final state.
    # Unknown acceptance must be reconciled by order id, even after the local deadline.
    due=await db.first("SELECT session_id FROM release_slots WHERE session_id IS NOT NULL AND issued_at IS NULL AND hold_expires_at<? ORDER BY hold_expires_at LIMIT 1",int(time.time()))
    if due:
        try: await release_checkout(db,env,due["session_id"],expire_open=True)
        except HTTPException: pass  # Retain inventory while Stripe is unavailable.

@api.post("/api/purchase/cancel")
async def cancel_checkout(request:Request):
    env=env_for(request);gateway(request,env);db=DB(env.DB)
    checkout_origin(request, env, "Return to the Outloud website to cancel checkout.")
    await rate_limit(db,request,"cancel",12)
    claim=request.cookies.get(COOKIE,"")
    row=await db.first("SELECT session_id FROM checkout_claims WHERE claim_hash=? AND expires_at>?",digest(claim),int(time.time())) if claim else None
    expected=request.headers.get("x-outloud-return")
    if not row or (expected is not None and not secrets.compare_digest(digest(row["session_id"]),expected)):
        return {"released":True}
    released=await release_checkout(db,env,row["session_id"],expire_open=True)
    paid=await db.first("SELECT session_id FROM licenses WHERE session_id=? AND status!='revoked'",row["session_id"])
    payload={"released":released}
    if paid: payload["purchase_url"]="/purchase/?session_id="+row["session_id"]
    return JSONResponse(payload,status_code=200 if released else 202)

@api.get("/api/purchase/availability")
async def availability(request:Request):
    env=env_for(request);gateway(request,env)
    await ensure_inventory_environment(DB(env.DB),env)
    await reconcile_due_hold(DB(env.DB),env)
    row=await DB(env.DB).first("SELECT COUNT(*) AS total,SUM(CASE WHEN issued_at IS NOT NULL THEN 1 ELSE 0 END) AS issued,SUM(CASE WHEN issued_at IS NULL AND (claim_hash IS NOT NULL OR session_id IS NOT NULL) THEN 1 ELSE 0 END) AS held,SUM(CASE WHEN issued_at IS NULL AND claim_hash IS NULL AND session_id IS NULL THEN 1 ELSE 0 END) AS remaining FROM release_slots")
    return {**row,"environment":config(env,"PAYMENT_MODE","test"),"catalogue":catalogue(env)}

@api.get("/api/purchase/pricing")
async def checkout_pricing(request: Request):
    env = env_for(request)
    gateway(request, env)
    return JSONResponse(
        catalogue(env),
        headers={"Cache-Control": "private, no-store"},
    )

@api.post("/api/purchase/start")
async def start(request:Request):
    env=env_for(request);gateway(request,env);db=DB(env.DB)
    await ensure_inventory_environment(db,env)
    await rate_limit(db,request,"checkout",6)
    await reconcile_due_hold(db,env)
    site = checkout_origin(request, env, "Open checkout from the Outloud website.")
    currency = checkout_currency(request)
    live=config(env,"PAYMENT_MODE","test")=="live"
    try:
        acceptance=await request.json()
    except ValueError:
        acceptance=None
    hosted=isinstance(acceptance,dict) and acceptance.get("hosted_terms")==VERSION and acceptance.get("plan","founding")=="founding"
    if not isinstance(acceptance,dict) or (not hosted and acceptance.get('accepted')!=VERSION):
        raise HTTPException(422,"Review and accept the current terms before checkout.")
    plan=acceptance.get("plan","founding")
    operation=acceptance.get("operation")
    if operation is not None and (not isinstance(operation,str) or not re.fullmatch("[a-f0-9]{64}",operation)):
        raise HTTPException(422,"Invalid checkout attempt.")
    if plan in ("launch","growth","scale"):
        if not catalogue(env)["plans"][plan]["enabled"]:
            raise HTTPException(503,"Monthly plans are not yet available.")
        claim=(hmac.new(config(env,"LICENSE_ISSUER_V1").encode(),
                        f"monthly:{site}:{plan}:{operation}".encode(),hashlib.sha256).hexdigest()
               if operation else secrets.token_urlsafe(32))
        checkout=await billing_checkout(db,env,plan,PLANS[plan][1],digest(claim))
        sid=checkout.pop("session")
        await db.run("INSERT OR IGNORE INTO checkout_claims VALUES(?,?,?)",digest(claim),sid,int(time.time())+3600)
        if not await db.first("SELECT 1 FROM checkout_claims WHERE claim_hash=? AND session_id=?",digest(claim),sid):
            raise HTTPException(409,"Checkout needs review.")
        response=JSONResponse(checkout)
        response.set_cookie(COOKIE,claim,max_age=3600,secure=True,httponly=True,samesite="lax",path="/")
        return response
    if plan!="founding" or not catalogue(env)["plans"]["founding"]["enabled"]:
        raise HTTPException(503,"Checkout is not yet available.")
    price=config(env,"STRIPE_FOUNDING_PRICE")
    # Reuse an unpaid checkout when a buyer returns with browser Back. This
    # prevents repeat clicks from consuming more founding places/customers.
    previous=request.cookies.get(COOKIE, "")
    if previous:
        existing=await db.first("SELECT c.session_id,f.price_id FROM checkout_claims c JOIN release_slots f ON f.session_id=c.session_id WHERE c.claim_hash=? AND c.expires_at>? AND f.issued_at IS NULL AND f.hold_expires_at>?",digest(previous),int(time.time()),int(time.time()))
        if existing:
            open_session=await stripe(env,"GET","checkout/sessions/"+existing["session_id"])
            if (open_session.get("status")=="open" and open_session.get("payment_status")=="unpaid"
                and open_session.get("client_reference_id")==digest(previous) and existing["price_id"]==price
                and open_session.get("amount_total")==9999 and open_session.get("currency")==currency and open_session.get("livemode") is (config(env,"PAYMENT_MODE","test")=="live")):
                return JSONResponse({"url":open_session["url"],"return_token":digest(existing["session_id"]),"environment":config(env,"PAYMENT_MODE","test")})
    # The browser keeps a high-entropy retry proof until it receives a redirect.
    # Bind even an ambiguous POST to the same Stripe key, parameters and slot.
    claim=(hmac.new(config(env,"LICENSE_ISSUER_V1").encode(),
                    ("checkout:"+site+":"+operation).encode(),hashlib.sha256).hexdigest()
           if operation else secrets.token_urlsafe(32))
    claim_hash=digest(claim)
    now=int(time.time())
    expiry=now+3600
    existing=await db.first("SELECT * FROM release_slots WHERE claim_hash=?",claim_hash)
    if existing:
        if (existing["issued_at"] or existing["price_id"]!=price or existing["terms"]!=VERSION
                or existing["hold_expires_at"]<=now):
            raise HTTPException(409,"This order needs review. Check your receipt before trying again.")
        expiry=existing["hold_expires_at"]
    else:
        if await db.first("SELECT 1 FROM checkout_claims WHERE claim_hash=?",claim_hash):
            raise HTTPException(409,"This order has closed.")
        try:
            slot=await db.first(RESERVE_SLOT,claim_hash,expiry,price,VERSION,None if hosted else iso())
        except Exception:
            raise HTTPException(409,"Check your existing checkout and try again.") from None
        if not slot: raise HTTPException(409,"All founding licenses are taken or in checkout. Please check back at launch.")
    try:
        payment_options=({"allowed_payment_method_types[0]":"card"} if live else
                         {"payment_method_configuration":config(env,"STRIPE_PAYMENT_METHOD_CONFIGURATION")})
        logo="https://tryoutloud.xyz/assets/outloud-mascot.png"
        session=await stripe(env,"POST","checkout/sessions",{
            "mode":"payment","customer_creation":"always",**payment_options,
            "expand[0]":"line_items","expires_at":str(expiry),
            "branding_settings[display_name]":"Outloud","branding_settings[font_family]":"inter",
            "branding_settings[button_color]":"#302924","branding_settings[background_color]":"#fff0df",
            "branding_settings[icon][type]":"url","branding_settings[icon][url]":logo,
            "branding_settings[logo][type]":"url","branding_settings[logo][url]":logo,
            "line_items[0][price]":price,"adaptive_pricing[enabled]":"false",
            "client_reference_id":claim_hash,
            "line_items[0][quantity]":"1","metadata[outloud_offer]":OFFER,
            "payment_intent_data[metadata][outloud_offer]":OFFER,
            "integration_identifier":"outloud_"+"".join(chr(97+int(x,16)) for x in claim_hash[:8]),
            "success_url":site+"/purchase/?session_id={CHECKOUT_SESSION_ID}",
            "cancel_url":site+"/?checkout=cancelled#pricing",
            "metadata[terms_version]":VERSION,
            **({"consent_collection[terms_of_service]":"required","metadata[hosted_terms]":VERSION,
                "custom_text[terms_of_service_acceptance][message]":f"I accept the [terms]({site}/terms/) and [refund policy]({site}/refunds/)."} if hosted else {}),
            "metadata[purchase_currency]":currency,
            "custom_text[submit][message]":("Pre-order for Mac. Pay £99.99 now. Your 12 months start when the app is available. No automatic renewal." if live else "£99.99 for 12 months, 3 projects, 3,000 shared credits monthly. No renewal."),
        },"checkout-"+digest(claim))
        if not await db.first("""UPDATE release_slots SET session_id=? WHERE claim_hash=?
                AND issued_at IS NULL AND (session_id IS NULL OR session_id=?) RETURNING slot""",
                session["id"],claim_hash,session["id"]):
            raise HTTPException(409,"Order already processed.")
        lines=session.get("line_items") or {}
        items=lines.get("data") or []
        if (session.get("livemode") is not live or session.get("currency")!="gbp" or session.get("payment_method_types")!=["card"]
                or session.get("status")!="open" or session.get("payment_status")!="unpaid"
                or session.get("amount_total")!=9999 or session.get("amount_subtotal")!=9999
                or session.get("client_reference_id")!=claim_hash or session.get("mode")!="payment"
                or lines.get("has_more") or len(items)!=1 or items[0].get("quantity")!=1
                or (items[0].get("price") or {}).get("id")!=price):
            raise HTTPException(409,"Checkout needs review.")
    except Exception:
        # Stripe may have accepted a timed-out request. Never recycle it blindly.
        await db.run("INSERT OR IGNORE INTO payment_review VALUES(?,?,?,NULL)",claim_hash,"creation_uncertain",iso())
        raise
    await db.run("INSERT OR IGNORE INTO checkout_claims(claim_hash,session_id,expires_at) VALUES (?,?,?)",claim_hash,session["id"],expiry+82800)
    if not await db.first("SELECT 1 FROM checkout_claims WHERE claim_hash=? AND session_id=?",claim_hash,session["id"]):
        raise HTTPException(409,"Check your order with support.")
    await db.run("UPDATE payment_review SET resolved=? WHERE session_id=? AND reason='creation_uncertain'",iso(),claim_hash)
    response=JSONResponse({"url":session["url"],"return_token":digest(session["id"]),"environment":config(env,"PAYMENT_MODE","test")})
    response.set_cookie(COOKIE,claim,max_age=86400,secure=True,httponly=True,samesite="lax",path="/")
    return response

@api.get("/api/purchase/license")
async def purchase_license(request:Request,session_id:str):
    env=env_for(request);gateway(request,env);db=DB(env.DB)
    await rate_limit(db,request,"claim",60)
    claim=request.cookies.get(COOKIE,"")
    row=await db.first("SELECT session_id,expires_at FROM checkout_claims WHERE claim_hash=?",digest(claim)) if claim else None
    if not row or row["session_id"]!=session_id or row["expires_at"]<time.time():
        raise HTTPException(403,"Open this page in the browser you used to pay. If you need help, email wirebuilds@icloud.com with your receipt.")
    session=await stripe(env,"GET","checkout/sessions/"+session_id)
    # Webhooks fulfill independently. This verified return-path call also handles
    # the case where a buyer returns before Stripe delivers its webhook.
    if session.get("id")!=session_id:
        raise HTTPException(409,"Order verification failed.")
    license=(await billing_paid(db,env,session_id) if session.get("mode")=="subscription"
             else await fulfill(db,env,session))
    if not license: return JSONResponse({"status":"processing"},status_code=202)
    if license["status"]=="revoked": raise HTTPException(403,"This license is no longer active. Contact support with your receipt.")
    if await db.first("SELECT subject FROM release_subjects WHERE session_id=?",session_id):
        # Exchange one browser claim for a delivery-only cookie. Replaying the
        # original claim cannot mint a second delivery session.
        delivery=request.cookies.get("__Host-outloud-delivery","")
        prior=await db.first("SELECT proof FROM delivery_claims WHERE session_id=?",session_id)
        if prior:
            if not delivery or not secrets.compare_digest(digest(delivery),prior["proof"]):
                raise HTTPException(403,"Use the browser where you collected your license or contact support.")
        else:
            delivery=secrets.token_urlsafe(32)
            result=await db.first("INSERT OR IGNORE INTO delivery_claims VALUES(?,?,?) RETURNING session_id",session_id,digest(delivery),iso())
            if not result: raise HTTPException(409,"License delivery is already in progress.")
    else:
        delivery=None
    terms=await account_terms(db,session_id)
    original=await db.first("SELECT original_start,original_end FROM plan_transitions WHERE owner_session=?",session_id)
    if original:
        if await db.first("SELECT 1 FROM payment_risks WHERE payment_intent=?",license["payment_intent"]):
            raise HTTPException(403,"Contact support about your original purchase.")
        license=dict(license,access_starts_at=original["original_start"],access_ends_at=original["original_end"])
        terms=dict(terms,plan_id="founding",renewal_off=False)
    plan=terms["plan_id"]
    payload={"plan":catalogue(env)["plans"].get(plan),"renewal_off":terms["renewal_off"],
            "status":license["status"],"license_key":key_for(session_id,config(env,"LICENSE_ISSUER_V1")),"order":session_id,
            "environment":"live" if license["livemode"] else "test",
            "holder_name":str((session.get("customer_details") or {}).get("name") or "")[:100],"issued_at":license["created_at"],
            "founding_number":await number(db,env,session_id),
            "access_starts_at":license["access_starts_at"],"access_ends_at":license["access_ends_at"],"target_launch":"2026-12-20"}

    response=JSONResponse(payload,headers={"Cache-Control":"private, no-store"})
    if delivery:
        response.set_cookie("__Host-outloud-delivery",delivery,max_age=3600,secure=True,httponly=True,samesite="lax",path="/")
    return response

@api.post("/webhooks/stripe")
async def webhook(request:Request):
    env=env_for(request);body=await request.body()
    if len(body)>262144: raise HTTPException(413,"Payload too large.")
    values=request.headers.get("stripe-signature","").split(",")
    timestamp=next((v[2:] for v in values if v.startswith("t=")),"")
    if not timestamp.isdigit() or abs(time.time()-int(timestamp))>300: raise HTTPException(400,"Invalid signature.")
    secret=config(env,"STRIPE_WEBHOOK_SECRET")
    if not secret: raise HTTPException(503,"Webhook is not configured.")
    expected=hmac.new(secret.encode(),timestamp.encode()+b"."+body,hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected,v[3:]) for v in values if v.startswith("v1=")): raise HTTPException(400,"Invalid signature.")
    try: event=json.loads(body);item=event["data"]["object"]
    except (ValueError,KeyError,TypeError): raise HTTPException(400,"Invalid event.")
    expected_live=config(env,"PAYMENT_MODE","test")=="live"
    if event.get("livemode") is not expected_live or not str(event.get("id","")).startswith("evt_"): raise HTTPException(400,"Invalid environment.")
    db=DB(env.DB)
    if await db.first("SELECT id FROM events WHERE id=?",event["id"]): return {"received":True}
    kind=event.get("type")
    await db.run("INSERT OR IGNORE INTO payment_inbox VALUES(?,?,?,?)",event["id"],kind,item.get("id"),iso())
    if kind in ("invoice.paid","invoice.payment_failed","invoice.payment_action_required",
                "customer.subscription.updated","customer.subscription.deleted"):
        invoice=kind.startswith("invoice.")
        sub=((item.get("parent") or {}).get("subscription_details") or {}).get("subscription") if invoice else item.get("id")
        order=await db.first("SELECT * FROM billing_orders WHERE subscription=?",sub)
        if order:
            await reconcile_subscription(db,env,order,item.get("id") if kind=="invoice.paid" else None)
    elif kind in ("checkout.session.completed","checkout.session.async_payment_succeeded"):
        if item.get("metadata",{}).get("billing_order"):
            await billing_paid(db,env,item["id"])
        # Ignore unrelated checkouts, even in the same Stripe account.
        if item.get("metadata",{}).get("outloud_offer")==OFFER: await fulfill(db,env,item)
    elif kind in ("payment_intent.payment_failed","payment_intent.canceled"):
        pi_id=item.get("id","")
        if item.get("metadata",{}).get("outloud_offer")==OFFER and pi_id.startswith("pi_"):
            current=await stripe(env,"GET","payment_intents/"+pi_id)
            # A delayed failure event must not cancel a newer successful retry
            # or a payment currently awaiting authentication/settlement.
            if current.get("status") in ("requires_payment_method","canceled"):
                sessions=await stripe(env,"GET","checkout/sessions?payment_intent="+pi_id+"&limit=100")
                for session in sessions.get("data",[]):
                    if session.get("metadata",{}).get("outloud_offer")==OFFER:
                        if not await release_checkout(db,env,session["id"],expire_open=True):
                            raise HTTPException(503,"Payment status is still being confirmed.")
    elif kind in ("charge.refunded","charge.dispute.created"):
        pi=item.get("payment_intent")
        if isinstance(pi,str) and kind=="charge.refunded" and item.get("refunded") is False:
            await db.run("INSERT OR IGNORE INTO payment_review VALUES(?,?,?,NULL)",pi,"partial_refund",iso())
        elif isinstance(pi,str):
            await db.run("INSERT OR IGNORE INTO payment_risks(payment_intent,event_id) VALUES (?,?)",pi,event["id"])
            # A historical founding payment must not revoke a separate paid subscription.
            await db.run("""UPDATE licenses SET status='revoked' WHERE payment_intent=?
                AND NOT EXISTS (SELECT 1 FROM plan_transitions t WHERE t.owner_session=licenses.session_id)""",pi)
            await db.run("""INSERT OR IGNORE INTO payment_review
                SELECT ?, 'prior_founder_payment', ?, NULL FROM licenses l
                JOIN plan_transitions t ON t.owner_session=l.session_id WHERE l.payment_intent=?""",pi,iso(),pi)
            await db.run("""INSERT OR IGNORE INTO payment_review SELECT ?, 'unmatched_payment', ?, NULL
                WHERE NOT EXISTS (SELECT 1 FROM licenses WHERE payment_intent=?)
                AND NOT EXISTS (SELECT 1 FROM billing_orders WHERE payment=?)""",pi,iso(),pi,pi)
            await db.run("UPDATE billing_orders SET state='reversed' WHERE payment=?",pi)
    elif kind in ("checkout.session.async_payment_failed","checkout.session.expired"):
        if kind=="checkout.session.expired" and item.get("metadata",{}).get("billing_order"):
            current=await stripe(env,"GET","checkout/sessions/"+item["id"])
            if (current.get("livemode") is expected_live and current.get("status")=="expired"
                    and current.get("payment_status")=="unpaid" and current.get("id")==item["id"]):
                await db.run("""UPDATE billing_orders SET state='expired'
                    WHERE session=? AND id=? AND state='pending' AND subscription IS NULL""",
                    item["id"],current.get("client_reference_id"))
        if not await release_checkout(db,env,item["id"]):
            raise HTTPException(503,"Awaiting definitive payment status.")
    else: return {"received":True}
    await db.run("INSERT OR IGNORE INTO events(id,type) VALUES (?,?)",event["id"],kind)
    return {"received":True}

class Activation(BaseModel):
    license_key:str=Field(min_length=10,max_length=128)
    device_id:str=Field(min_length=16,max_length=128,pattern=r"^[a-zA-Z0-9-]+$")

@api.post("/v1/licenses/activate")
async def activate(data:Activation,request:Request):
    env=env_for(request);db=DB(env.DB);await rate_limit(db,request,"activate",20)
    key=canonical_key(data.license_key)
    row=await db.first("SELECT * FROM licenses WHERE key_hash=?",digest(key))
    if not row or row["status"]=="revoked": raise HTTPException(403,"This license could not be activated.")
    if bool(row["livemode"]) != (config(env,"PAYMENT_MODE","test")=="live"):
        raise HTTPException(403,"License environment mismatch.")
    if row["status"]!="reserved" and (not row["access_ends_at"] or datetime.fromisoformat(row["access_ends_at"]).timestamp()<=time.time()):
        result={"status":"expired","unlocked":False,"environment":config(env,"PAYMENT_MODE","test"),
                "message":"Your access has ended. Contact support if you need help."}
        if (row["status"]=="active" and billing_enabled(env)
                and await db.first("""SELECT 1 FROM release_slots r WHERE r.session_id=? AND r.customer IS NOT NULL
                    AND NOT EXISTS(SELECT 1 FROM plan_transitions WHERE owner_session=r.session_id)""",row["session_id"])):
            result["continuation"]={k:v for k,v in catalogue(env)["plans"].items()
                                    if v["renewal"]=="monthly" and config(env,"STRIPE_"+k.upper()+"_PRICE")}
            result["message"]="Your Founding License has ended. Continuing is optional."
        return result
    device=digest(data.device_id)
    # One atomic statement enforces the two-device limit under concurrent requests.
    token=secrets.token_urlsafe(32)
    await db.run("INSERT INTO activations(session_id,device_hash,token_hash) SELECT ?,?,? WHERE (SELECT COUNT(*) FROM activations WHERE session_id=?)<2 OR EXISTS(SELECT 1 FROM activations WHERE session_id=? AND device_hash=?) ON CONFLICT(session_id,device_hash) DO UPDATE SET token_hash=excluded.token_hash",row["session_id"],device,digest(token),row["session_id"],row["session_id"],device)
    saved=await db.first("SELECT token_hash FROM activations WHERE session_id=? AND device_hash=?",row["session_id"],device)
    if not saved or saved["token_hash"]!=digest(token): raise HTTPException(409,"This license is already active on two Macs. Contact support to move it.")
    return {**await account_terms(db,row["session_id"]),"status":row["status"],"unlocked":row["status"]=="active","preorder_verified":True,"environment":config(env,"PAYMENT_MODE","test"),"device_token":token,"launch_at":"2026-12-20T00:00:00+03:00","access_starts_at":row["access_starts_at"],"access_ends_at":row["access_ends_at"],"founding_number":await number(db,env,row["session_id"])}

class Lease(BaseModel):
    device_token:str=Field(min_length=32,max_length=128)

@api.post("/v1/licenses/check")
async def check(data:Lease,request:Request):
    env=env_for(request);db=DB(env.DB)
    # Several desktops can share a research proxy, each polling every 1.2s.
    row=await db.first("SELECT l.session_id,l.livemode,l.status,l.access_starts_at,l.access_ends_at,f.slot AS founding_number FROM licenses l JOIN activations a ON l.session_id=a.session_id LEFT JOIN founding_slots f ON f.session_id=l.session_id WHERE a.token_hash=?",digest(data.device_token))
    if not row:
        await rate_limit(db,request,"invalid-check",120)
        raise HTTPException(403,"License session not found.")
    await rate_limit(db,request,"check",900,scope=data.device_token)
    if bool(row["livemode"]) != (config(env,"PAYMENT_MODE","test")=="live"):
        raise HTTPException(403,"License environment mismatch.")
    active=row["status"]=="active" and bool(row["access_ends_at"]) and datetime.fromisoformat(row["access_ends_at"]).timestamp()>time.time()
    fresh=await db.first("SELECT slot FROM release_slots WHERE session_id=?",row["session_id"])
    return {**await account_terms(db,row["session_id"]),"access_starts_at":row["access_starts_at"],"catalogue":catalogue(env),"license_subject":digest(row["session_id"]),"status":row["status"] if active or row["status"]!="active" else "expired","unlocked":active,"preorder_verified":row["status"] in ("reserved","active") and (row["status"]=="reserved" or active),"environment":config(env,"PAYMENT_MODE","test"),"launch_at":"2026-12-20T00:00:00+03:00","access_ends_at":row["access_ends_at"],"founding_number":fresh["slot"] if fresh else founding_number(row["founding_number"],env)}

@api.post("/v1/licenses/deactivate")
async def deactivate(data:Lease,request:Request):
    env=env_for(request)
    db=DB(env.DB)
    await rate_limit(db,request,"deactivate",20)
    await db.run("DELETE FROM activations WHERE token_hash=?",digest(data.device_token))
    return {"environment":config(env,"PAYMENT_MODE","test"),"status":"deactivated","unlocked":False}


class Subject(BaseModel):
    subject:str=Field(pattern=r"^[a-f0-9]{64}$")


@api.post("/internal/research/access")
async def research_access(data:Subject,request:Request):
    env=env_for(request)
    secret=config(env,"RESEARCH_SERVICE_SECRET")
    if not secret or not secrets.compare_digest(request.headers.get("authorization",""),"Bearer "+secret):
        raise HTTPException(403,"Service authentication required.")
    row=await DB(env.DB).first("""SELECT session_id,status,access_starts_at,access_ends_at,livemode FROM licenses
        JOIN release_subjects USING(session_id) WHERE subject=?""",data.subject)
    if not row or row["status"]!="active" or not row["access_ends_at"] or datetime.fromisoformat(row["access_ends_at"]).timestamp()<=time.time():
        raise HTTPException(403,"Active access required.")
    terms=await account_terms(DB(env.DB),row.pop("session_id"))
    return {**row,**terms,"catalogue":catalogue(env),"license_subject":data.subject,
            "environment":"live" if row["livemode"] else "test","unlocked":True}


class Release(BaseModel):
    session_id:str=Field(pattern=r"^cs_[a-zA-Z0-9_]+$",max_length=300)

@api.post("/admin/release")
async def release(data:Release,request:Request):
    env=env_for(request)
    secret=config(env,"ADMIN_SECRET")
    if not secret or not secrets.compare_digest(request.headers.get("authorization",""),"Bearer "+secret): raise HTTPException(403,"Not authorized.")
    start=iso();end=year_after(start);db=DB(env.DB)
    await db.run("UPDATE licenses SET status='active',access_starts_at=?,access_ends_at=? WHERE session_id=? AND status='reserved'",start,end,data.session_id)
    row=await db.first("SELECT status,access_starts_at,access_ends_at FROM licenses WHERE session_id=?",data.session_id)
    if not row: raise HTTPException(404,"Order not found.")
    return row

class Reconciliation(Release):
    ticket:str=Field(pattern=r"^[A-Z]{2,10}-[0-9]{1,10}$")


@api.post("/admin/reconcile")
async def reconcile_order(data:Reconciliation,request:Request):
    """Repair a known sandbox order from Stripe records. No payment or email creation."""
    env=env_for(request)
    secret=config(env,"ADMIN_SECRET")
    if not secret or not secrets.compare_digest(request.headers.get("authorization",""),"Bearer "+secret):
        raise HTTPException(403,"Not authorized.")
    if config(env,"PAYMENT_MODE","test")!="test" or not data.session_id.startswith("cs_test_"):
        raise HTTPException(403,"Sandbox only.")
    db=DB(env.DB)
    sid=data.session_id
    slot=await db.first("SELECT slot FROM release_slots WHERE session_id=?",sid)
    order=await db.first("SELECT plan FROM billing_orders WHERE session=?",sid)
    if not slot and not order:
        raise HTTPException(404,"Unknown order.")
    audit=secrets.token_hex(16)
    await db.run("INSERT INTO support_reconciliation VALUES(?,?,?,?,NULL)",audit,data.ticket,sid,iso())
    if slot:
        session=await stripe(env,"GET","checkout/sessions/"+sid)
        if session.get("id")!=sid:
            raise HTTPException(409,"Order mismatch.")
        if session.get("payment_status")=="paid":
            await fulfill(db,env,session)
        elif session.get("status")=="expired":
            await release_checkout(db,env,sid)
    else:
        await billing_paid(db,env,sid)
    result=await db.first("""SELECT l.status,d.consumed IS NOT NULL AS collected FROM licenses l
        LEFT JOIN delivery_claims d USING(session_id) WHERE l.session_id=?""",sid)
    state=await db.first("SELECT state FROM billing_orders WHERE session=?",sid)
    await db.run("UPDATE support_reconciliation SET finished=? WHERE id=?",iso(),audit)
    return {"license":result,"billing":state}


class Recovery(BaseModel):
    session_id:str=Field(pattern=r"^cs_[a-zA-Z0-9_]+$",max_length=300)
    email:str=Field(min_length=3,max_length=254)

@api.post("/admin/recover")
async def recover(data:Recovery,request:Request):
    env=env_for(request);secret=config(env,"ADMIN_SECRET")
    if not secret or not secrets.compare_digest(request.headers.get("authorization",""),"Bearer "+secret): raise HTTPException(403,"Not authorized.")
    row=await DB(env.DB).first("SELECT email,status FROM licenses WHERE session_id=?",data.session_id)
    if not row or row["email"].casefold()!=data.email.strip().casefold(): raise HTTPException(404,"Matching order not found.")
    if row["status"]=="revoked": raise HTTPException(403,"License revoked.")
    return {"license_key":key_for(data.session_id,config(env,"LICENSE_ISSUER_V1")),"status":row["status"]}

# workers import is isolated so the same app can run in normal CPython tests.
try:
    from workers import asgi
    Default=asgi.entrypoint(api)
except ImportError:
    pass


class OrderStatus(BillingAction):
    operation:str=Field(pattern=r"^[a-fA-F0-9-]{36}$")
    cancel:bool=False


@api.post("/v1/billing/status")
async def order_status(data:OrderStatus,request:Request):
    env=env_for(request)
    db=DB(env.DB)
    if live_mode(env) and not billing_enabled(env):
        raise HTTPException(403,"Checkout unavailable.")
    owner=await device_order(db,env,data.device_token)
    order=digest(owner["session_id"]+":"+data.operation)
    return await credit_result(db,env,order,data.cancel,owner['session_id'])


def return_ticket(env,order,cancel):
    msg=f"credit-return:{order}:{int(cancel)}"
    return order+"."+hmac.new(config(env,"LICENSE_ISSUER_V1").encode(),msg.encode(),hashlib.sha256).hexdigest()


class CreditReturn(BaseModel):
    ticket:str=Field(pattern=r"^[0-9a-f]{64}\.[0-9a-f]{64}$")
    cancel:bool=False


@api.post("/api/purchase/credit-result")
async def credit_return(data:CreditReturn,request:Request):
    env=env_for(request)
    gateway(request,env)
    order=data.ticket[:64]
    if not secrets.compare_digest(data.ticket,return_ticket(env,order,data.cancel)):
        raise HTTPException(403,"Invalid return link.")
    db=DB(env.DB)
    await rate_limit(db,request,"credit-return",40)
    return await credit_result(db,env,order,data.cancel)


async def credit_result(db,env,order,cancel,owner=None):
    row=await db.first("""SELECT session,state,customer,owner_session,pence FROM billing_orders
        WHERE id=? AND plan='topup' AND environment=?""",order,config(env,"PAYMENT_MODE","test"))
    if owner and row and row['owner_session']!=owner:
        raise HTTPException(403,"Order mismatch.")
    if not row or not row['session']:
        raise HTTPException(409,"Retry the same order to recover checkout.")
    amount=row['pence']
    sid=row['session']
    if row['state']=='pending':
        session=await stripe(env,"GET","checkout/sessions/"+sid)
        if (session.get('livemode') is not live_mode(env) or session.get('customer')!=row['customer']
                or session.get('client_reference_id')!=order or session.get('id')!=sid):
            raise HTTPException(409,"Checkout needs review.")
        if cancel and session['status']=='open' and session['payment_status']=='unpaid':
            session=await stripe(env,"POST","checkout/sessions/"+sid+"/expire",{},"expire-"+order)
        if session['payment_status']=='paid':
            await billing_paid(db,env,sid)
        elif session['status']=='expired' and session['payment_status']=='unpaid':
            await db.run("UPDATE billing_orders SET state='expired' WHERE id=? AND state='pending'",order)
        row=await db.first("SELECT state FROM billing_orders WHERE id=?",order)
    return {'state':row['state'], 'credits':amount, 'environment':config(env,"PAYMENT_MODE","test")}


@api.post("/v1/billing/history")
async def payment_history(data:BillingAction,request:Request):
    env=env_for(request)
    db=DB(env.DB)
    if live_mode(env) and not billing_enabled(env):
        raise HTTPException(403,"Billing history unavailable.")
    owner=await device_order(db,env,data.device_token)
    customer=owner['customer']
    if not re.fullmatch(r'cus_[A-Za-z0-9]+',customer):
        raise HTTPException(409,"Payment account unavailable.")
    charges=await stripe(env,'GET','charges?customer='+customer+'&limit=100')
    entries=[]
    for charge in charges['data']:
        if (charge.get('livemode') is not live_mode(env) or charge.get('customer')!=customer
                or charge.get('currency')!='gbp' or not charge.get('payment_intent')):
            continue
        payment=charge['payment_intent']
        order=await db.first("""SELECT plan FROM billing_orders WHERE owner_session=? AND payment=?
            UNION ALL SELECT 'founding' AS plan FROM licenses WHERE session_id=? AND payment_intent=?""",
            owner['session_id'],payment,owner['session_id'],payment)
        if not order:
            continue
        status='refunded' if charge['refunded'] else 'partially refunded' if charge['amount_refunded'] else charge['status']
        entries.append(dict(date=charge['created'],pence=charge['amount'],status=status,
                            title='Credit purchase' if order['plan']=='topup' else 'Founding License',
                            receipt=charge.get('receipt_url')))
    return {'entries':entries, 'environment':config(env,"PAYMENT_MODE","test")}
