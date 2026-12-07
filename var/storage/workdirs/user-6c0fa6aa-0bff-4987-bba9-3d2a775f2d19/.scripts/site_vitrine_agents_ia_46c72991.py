from pathlib import Path

html = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Agents IA pour Entreprises - Madagascar</title>
<style>
  :root{
    --bg:#0F172A; --bg2:#1E1B4B; --bg3:#312E81;
    --cyan:#22D3EE; --violet:#A78BFA; --light:#E2E8F0; --muted:#CBD5E1;
    --card:#1E293B; --border:#334155;
  }
  *{margin:0;padding:0;box-sizing:border-box;}
  body{font-family:'Segoe UI',Arial,sans-serif;background:var(--bg);color:var(--light);line-height:1.6;}
  .wrap{max-width:1100px;margin:0 auto;padding:0 24px;}

  header{
    background:linear-gradient(135deg,var(--bg) 0%,var(--bg2) 55%,var(--bg3) 100%);
    padding:80px 0 100px;position:relative;overflow:hidden;
  }
  header::before{
    content:"";position:absolute;top:-120px;right:-100px;width:420px;height:420px;
    background:radial-gradient(circle,rgba(34,211,238,.45),transparent 70%);
  }
  header::after{
    content:"";position:absolute;bottom:-140px;left:-120px;width:460px;height:460px;
    background:radial-gradient(circle,rgba(167,139,250,.4),transparent 70%);
  }
  .badge{
    display:inline-block;border:2px solid var(--cyan);color:var(--cyan);
    padding:8px 22px;border-radius:30px;font-size:13px;font-weight:700;
    letter-spacing:2px;margin-bottom:28px;position:relative;z-index:2;
  }
  h1{font-size:clamp(38px,6vw,64px);font-weight:800;line-height:1.1;position:relative;z-index:2;}
  h1 .accent{color:var(--cyan);}
  .baseline{font-size:clamp(16px,2.2vw,22px);color:var(--muted);margin-top:20px;position:relative;z-index:2;}
  .zone{font-size:15px;font-weight:600;color:var(--muted);margin-top:10px;position:relative;z-index:2;}
  .cta{
    display:inline-block;margin-top:34px;background:var(--cyan);color:var(--bg);
    padding:14px 34px;border-radius:30px;font-weight:800;text-decoration:none;
    position:relative;z-index:2;transition:transform .15s ease;
  }
  .cta:hover{transform:translateY(-2px);}

  section{padding:70px 0;}
  h2{font-size:clamp(26px,4vw,38px);font-weight:800;margin-bottom:14px;}
  h2 .accent{color:var(--cyan);}
  .lead{color:var(--muted);font-size:18px;max-width:760px;margin-bottom:40px;}

  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:22px;}
  .card{
    background:var(--card);border:1px solid var(--border);border-radius:16px;
    padding:26px;transition:transform .15s ease,border-color .15s ease;
  }
  .card:hover{transform:translateY(-4px);border-color:var(--cyan);}
  .card .ico{
    width:44px;height:44px;border-radius:12px;background:var(--cyan);
    display:flex;align-items:center;justify-content:center;margin-bottom:16px;
    font-size:22px;color:var(--bg);font-weight:800;
  }
  .card h3{font-size:18px;margin-bottom:8px;}
  .card p{color:var(--muted);font-size:15px;}

  .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:22px;}
  .stat{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:28px;text-align:center;}
  .stat .num{font-size:40px;font-weight:800;color:var(--cyan);}
  .stat .lbl{color:var(--muted);font-size:14px;margin-top:6px;}

  .pricing{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:22px;}
  .price{
    background:var(--card);border:1px solid var(--border);border-radius:16px;padding:28px;
    display:flex;flex-direction:column;
  }
  .price h3{font-size:18px;margin-bottom:6px;}
  .price .amount{font-size:26px;font-weight:800;color:var(--cyan);margin:10px 0 14px;}
  .price ul{list-style:none;color:var(--muted);font-size:15px;}
  .price li{padding:5px 0;border-bottom:1px solid rgba(255,255,255,.05);}
  .price li:last-child{border-bottom:none;}

  .contact{background:linear-gradient(135deg,var(--bg2),var(--bg3));border-radius:20px;padding:50px;text-align:center;}
  .contact h2{margin-bottom:10px;}
  .contact p{color:var(--muted);margin-bottom:26px;}

  footer{padding:30px 0;text-align:center;color:var(--muted);font-size:14px;border-top:1px solid var(--border);}
  footer .accent{color:var(--cyan);font-weight:700;}
</style>
</head>
<body>

<header>
  <div class="wrap">
    <span class="badge">LANCEMENT DU PROJET</span>
    <h1>Agents IA <span class="accent">pour Entreprises</span></h1>
    <p class="baseline">L'IA qui parle malgache et comprend votre marché.</p>
    <p class="zone">Toliara et Antananarivo</p>
    <a class="cta" href="#contact">Rejoignez l'aventure IA</a>
  </div>
</header>

<section id="services">
  <div class="wrap">
    <h2>Nos <span class="accent">services</span></h2>
    <p class="lead">Cinq prestations pour automatiser votre entreprise, en français et en malgache.</p>
    <div class="grid">
      <div class="card"><div class="ico">1</div><h3>Audit IA</h3><p>Diagnostic de maturité numérique et feuille de route des cas d'usage prioritaires.</p></div>
      <div class="card"><div class="ico">2</div><h3>Agent conversationnel</h3><p>Chatbot IA WhatsApp et site web, support client disponible 24h/24.</p></div>
      <div class="card"><div class="ico">3</div><h3>Agent métier</h3><p>Automatisation de la facturation, des RH et de la gestion de stock.</p></div>
      <div class="card"><div class="ico">4</div><h3>Agent de prospection</h3><p>Qualification des leads et relances automatiques pour vendre plus.</p></div>
      <div class="card"><div class="ico">5</div><h3>Formation et support</h3><p>Formation des équipes et maintenance mensuelle incluse.</p></div>
    </div>
  </div>
</section>

<section id="marche">
  <div class="wrap">
    <h2>Un marché <span class="accent">sous-équipé</span></h2>
    <p class="lead">Le numérique progresse vite, l'IA opérationnelle reste quasi absente.</p>
    <div class="stats">
      <div class="stat"><div class="num">31 372</div><div class="lbl">entreprises actives</div></div>
      <div class="stat"><div class="num">99 %</div><div class="lbl">de PME</div></div>
      <div class="stat"><div class="num">85 %</div><div class="lbl">n'ont pas adopté l'IA</div></div>
      <div class="stat"><div class="num">2,5 M+</div><div class="lbl">utilisateurs WhatsApp Business</div></div>
    </div>
  </div>
</section>

<section id="tarifs">
  <div class="wrap">
    <h2>Offre et <span class="accent">tarifs</span></h2>
    <p class="lead">Un modèle hybride : mise en place puis abonnement mensuel, paiement mobile money accepté.</p>
    <div class="pricing">
      <div class="price"><h3>Audit IA</h3><div class="amount">1 500 000 MGA</div><ul><li>Diagnostic complet</li><li>Feuille de route</li><li>Restitution orale</li></ul></div>
      <div class="price"><h3>Agent conversationnel</h3><div class="amount">3 000 000 MGA</div><ul><li>WhatsApp / site web</li><li>Support 24/7</li><li>FR et MG</li></ul></div>
      <div class="price"><h3>Agent métier</h3><div class="amount">5 000 000 MGA</div><ul><li>Facturation</li><li>RH et stock</li><li>Sur mesure</li></ul></div>
      <div class="price"><h3>Agent de prospection</h3><div class="amount">4 000 000 MGA</div><ul><li>Qualification leads</li><li>Relances auto</li><li>Tableau de bord</li></ul></div>
      <div class="price"><h3>Formation IA</h3><div class="amount">800 000 MGA / pers</div><ul><li>Ateliers pratiques</li><li>Supportéquipe</li><li>Autonomie</li></ul></div>
      <div class="price"><h3>Maintenance</h3><div class="amount">500 000 MGA / mois</div><ul><li>Suivi mensuel</li><li>Optimisation</li><li>Support prioritaire</li></ul></div>
    </div>
  </div>
</section>

<section id="contact">
  <div class="wrap">
    <div class="contact">
      <h2>Parlons de votre <span class="accent">projet IA</span></h2>
      <p>Premier entrant sur un marché de 31 000 entreprises, avec un avantage de positionnement durable.</p>
      <a class="cta" href="mailto:carso@carso.mg">Contactez-nous</a>
    </div>
  </div>
</section>

<footer>
  <div class="wrap">
    <p><span class="accent">Daniello Solofoniaina</span> - Projet Agents IA Madagascar - Toliara et Antananarivo</p>
  </div>
</footer>

</body>
</html>
"""

p = Path("index.html")
p.write_text(html, encoding="utf-8")
print("OK", p.resolve(), len(html), "caracteres")