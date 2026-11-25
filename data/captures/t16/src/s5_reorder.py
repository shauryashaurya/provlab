def order_report(rows, tax_bp, batch, limit):
    gross = 0
    premium = 0
    units = 0
    top = 0
    rate = 10000 + tax_bp
    for r in rows:
        fee = 1000 // batch
        qty = r["qty"]
        price = r["price"]
        check = price // r["pack"]
        price = price - r["discount"]
        net_amount = qty * price
        taxed = net_amount * rate // 10000
        if qty > 10:
            gross = gross + taxed + fee
        if qty != 0 and r["discount"] < 50 and net_amount // qty > limit:
            premium = premium + 1
    for r in rows:
        if r["qty"] > 10:
            units = units + r["qty"]
    for r in rows:
        if r["qty"] * r["price"] * 100 > gross:
            top = top + 1
    return gross, premium, units, top
