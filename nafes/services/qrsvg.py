"""توليد QR كـ SVG محليًا (باستخدام مشفّر reportlab إن توفّر)، دون أي خدمة خارجية."""


def qr_svg(text, scale=6, border=3):
    from reportlab.graphics.barcode import qrencoder as qe
    enc = qe.QRCode(None, qe.QRErrorCorrectLevel.M)
    enc.addData(text)
    enc.make()
    n = enc.getModuleCount()
    size = (n + 2 * border) * scale
    rects = []
    for r in range(n):
        for c in range(n):
            if enc.isDark(r, c):
                rects.append(f"<rect x='{(c + border) * scale}' y='{(r + border) * scale}' width='{scale}' height='{scale}'/>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {size} {size}' width='{size}' height='{size}' shape-rendering='crispEdges'>"
            f"<rect width='{size}' height='{size}' fill='#fff'/><g fill='#062f42'>{''.join(rects)}</g></svg>")
