"""La Pur Puissance — intelligence mesurée : découvrir, apprendre, inventer, prouver.

Vision : Ferrari de l'intelligence (maximum de capacités, minimum de
ressources), indépendance d'architecture (classique, photonique,
neuromorphique, quantique, analogique, distribué), puissance démontrée
jamais proclamée. Matériel absent = dit absent, simulations étiquetées.
"""
__version__ = "1.4.0"
from .policy import Policy, Request, sign_request
from .memory import Memory
from .experts import Verdict, arbitrate
from .orchestrator import Orchestrator
from .verifiers import solve_sat, solve_linear_int, availability
from .loop import propose_verify
from .sandbox import run_sandboxed
from .states import Etat, Preuve, Capacite, Registre
from .channels import Canal, Contraintes, choisir_canal
from .specialists import consulter, SPECIALISTES
from .self_improve import AutoAmelioration
from .substrates import router, registre_supports
