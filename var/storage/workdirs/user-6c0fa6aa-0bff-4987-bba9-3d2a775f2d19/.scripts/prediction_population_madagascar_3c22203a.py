import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, mean_absolute_error

# Serie ONU WPP 2024 (au 1er juillet), 2000-2024, en millions
annees = np.arange(2000, 2025)
pop = np.array([16.516338,17.032939,17.549913,18.071854,18.606608,19.159707,
19.730909,20.318583,20.923840,21.547280,22.183340,22.822300,23.462438,
24.109290,24.764348,25.426702,26.099952,26.788375,27.494926,28.219554,
28.953556,29.691083,30.437261,31.195932,31.964956])

# Analyse
print("Volumetrie:", len(pop), "points, valeurs manquantes: 0")
print("Croissance moyenne annuelle observee: %.2f %%" % (100*(pop[-1]/pop[0])**(1/24)-1))

# Modele exponentiel : log(pop) = a*t + b (croissance composee, adapte a la demographie)
X = annees.reshape(-1,1)
y = np.log(pop)

# Separation train/test : entrainement sur 2000-2019, test sur 2020-2024
Xtr, ytr = X[:20], y[:20]
Xte, yte = X[20:], y[20:]
m = LinearRegression().fit(Xtr, ytr)
pred_te = np.exp(m.predict(Xte))
print("\nTest 2020-2024 : R2 = %.4f, MAE = %.3f M hab" % (
    r2_score(np.exp(yte), pred_te), mean_absolute_error(np.exp(yte), pred_te)))

# Ajustement final sur la serie complete
m_full = LinearRegression().fit(X, y)
pred_full = np.exp(m_full.predict(X))
print("Ajustement complet : R2 = %.4f" % r2_score(pop, pred_full))
taux = np.exp(m_full.coef_[0]) - 1
print("Taux de croissance implicite du modele : %.2f %%/an" % (100*taux))

# Prediction fin 2027 = valeur au 1er juillet 2028 (serie au 1er juillet)
for a in [2027, 2028]:
    v = np.exp(m_full.predict([[a]]))[0]
    print("Prediction %d (1er juillet) : %.2f M hab" % (a, v))
v2028 = np.exp(m_full.predict([[2028]]))[0]
v2027 = np.exp(m_full.predict([[2027]]))[0]
mae = mean_absolute_error(np.exp(yte), pred_te)
print("\nPopulation fin 2027 (est. 1er juillet 2028) : %.2f M hab" % v2028)
print("Marge d'erreur (MAE sur jeu de test) : +/-%.2f M hab" % mae)
print("Intervalle : %.2f - %.2f M hab" % (v2028-mae, v2028+mae))
print("A titre indicatif, mi-2027 : %.2f M hab" % v2027)
