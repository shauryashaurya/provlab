def order_report(rows, tax_bp, batch, limit):
    gross = 0
    premium = 0
    units = 0
    top = 0
    for r in rows:
        rate = 10000 + tax_bp
        fee = 1000 // batch
        qty = r["qty"]
        price = r["price"]
        list_amount = qty * price
        unused = list_amount * 2
        check = price // r["pack"]
        price = price - r["discount"]
        net_amount = list_amount
        taxed = (qty * price) * rate // 10000
        if qty > 0 and qty > 10:
            gross = gross + taxed + fee
        if qty != 0 and net_amount // qty > limit and r["discount"] < 50:
            premium = premium + 1
    for r in rows:
        if r["qty"] > 10:
            units = units + r["qty"]
    for r in rows:
        if r["qty"] * r["price"] * 100 > gross:
            top = top + 1
    return gross, premium, units, top
