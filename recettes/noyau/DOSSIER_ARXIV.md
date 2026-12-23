# Dossier arXiv du noyau Bzar

105 références, chaque identifiant revérifié auprès de l'API arXiv le 23/12/2026 (heure de Paris). Vérifié veut dire : l'article existe avec ce titre. La plupart n'ont été triés que sur titre et résumé, pas lus en entier. Le classement est un jugement de pertinence, pas une mesure.

## A. Ce qui a réellement servi au noyau
1. [2303.11366](https://arxiv.org/abs/2303.11366) (2023-03) Reflexion: Language Agents with Verbal Reinforcement Learning
   Utilisé. Réparation d'une recette à partir du résultat de son exécution.
2. [2305.16291](https://arxiv.org/abs/2305.16291) (2023-05) Voyager: An Open-Ended Embodied Agent with Large Language Models
   Utilisé (simplifié). Bibliothèque des recettes qui réussissent, redonnées en exemples.
3. [2408.08435](https://arxiv.org/abs/2408.08435) (2024-08) Automated Design of Agentic Systems
   Inspiration partielle. Boucle qui compare 5 façons de travailler écrites à la main et garde la meilleure ; aucun agent n'est inventé par l'IA.
4. [2505.22954](https://arxiv.org/abs/2505.22954) (2025-05) Darwin Godel Machine: Open-Ended Evolution of Self-Improving Agents
   Inspiration partielle. Sélection des candidats par exécution ; le noyau ne réécrit pas son propre code.
5. [2407.21787](https://arxiv.org/abs/2407.21787) (2024-07) Large Language Monkeys: Scaling Inference Compute with Repeated Sampling
   Utilisé (simplifié). Plusieurs candidats tirés, puis tri par vérification.
6. [2409.07429](https://arxiv.org/abs/2409.07429) (2024-09) Agent Workflow Memory
   Inspiration partielle. On mémorise des enchaînements entiers, sans les découper en sous-routines.
7. [2303.17651](https://arxiv.org/abs/2303.17651) (2023-03) Self-Refine: Iterative Refinement with Self-Feedback
   Inspiration : boucle de retour et correction (ici le retour vient de l'exécution).

## B. Proches, mais non implémentés
8. [2410.10762](https://arxiv.org/abs/2410.10762) (2024-10) AFlow: Automating Agentic Workflow Generation
   Étudié, non implémenté (pas de recherche arborescente).
9. [2507.19457](https://arxiv.org/abs/2507.19457) (2025-07) GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning
   Étudié, non implémenté (aucune évolution des instructions).
10. [2310.03714](https://arxiv.org/abs/2310.03714) (2023-10) DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines
   Étudié, non implémenté.
11. [2406.11695](https://arxiv.org/abs/2406.11695) (2024-06) Optimizing Instructions and Demonstrations for Multi-Stage Language Model Programs
   Étudié, non implémenté.
12. [2406.07496](https://arxiv.org/abs/2406.07496) (2024-06) TextGrad: Automatic "Differentiation" via Text
   Étudié, non implémenté.
13. [2309.03409](https://arxiv.org/abs/2309.03409) (2023-09) Large Language Models as Optimizers
   Étudié, non implémenté.
14. [2402.16823](https://arxiv.org/abs/2402.16823) (2024-02) Language Agents as Optimizable Graphs
   Étudié, non implémenté.
15. [2506.13131](https://arxiv.org/abs/2506.13131) (2025-06) AlphaEvolve: A coding agent for scientific and algorithmic discovery
   Étudié, non implémenté.
16. [2310.04406](https://arxiv.org/abs/2310.04406) (2023-10) Language Agent Tree Search Unifies Reasoning Acting and Planning in Language Models
   Étudié, non implémenté.
17. [2305.10601](https://arxiv.org/abs/2305.10601) (2023-05) Tree of Thoughts: Deliberate Problem Solving with Large Language Models
   Étudié, non implémenté.
18. [2308.09687](https://arxiv.org/abs/2308.09687) (2023-08) Graph of Thoughts: Solving Elaborate Problems with Large Language Models
   Étudié, non implémenté.
19. [2406.04692](https://arxiv.org/abs/2406.04692) (2024-06) Mixture-of-Agents Enhances Large Language Model Capabilities
   Étudié, non implémenté (un seul modèle).
20. [2305.14325](https://arxiv.org/abs/2305.14325) (2023-05) Improving Factuality and Reasoning in Language Models through Multiagent Debate
   Étudié, non implémenté (pas de débat).
21. [2305.17126](https://arxiv.org/abs/2305.17126) (2023-05) Large Language Models as Tool Makers
   Étudié, non implémenté (le noyau ne crée pas d'outils).
22. [2402.01030](https://arxiv.org/abs/2402.01030) (2024-02) Executable Code Actions Elicit Better LLM Agents
   Étudié, non implémenté (recettes en JSON, pas en code libre).
23. [2406.01297](https://arxiv.org/abs/2406.01297) (2024-06) When Can LLMs Actually Correct Their Own Mistakes? A Critical Survey of Self-Correction of LLMs
   Lecture utile : l'auto-correction sans signal externe est peu fiable ; d'où le juge par exécution.

## C. Contexte, non utilisé
24. [2606.20839](https://arxiv.org/abs/2606.20839) (2026-06) Process-Reward Tactic Evolution for Long-Horizon Bioinformatics Workflows
25. [2610.21791](https://arxiv.org/abs/2610.21791) (2026-10) RSIFlow: Adaptive Self-Improvement Workflows with an Evolving Meta-Agent
26. [2512.17102](https://arxiv.org/abs/2512.17102) (2025-12) Reinforcement Learning for Self-Improving Agent with Skill Library
27. [2607.22713](https://arxiv.org/abs/2607.22713) (2026-07) SEGRA: A Structured Experience Guided Reasoning Agent for Property Graph Question Answering
28. [2505.03673](https://arxiv.org/abs/2505.03673) (2025-05) RoboOS: A Hierarchical Embodied Framework for Cross-Embodiment and Multi-Agent Collaboration
29. [2609.04865](https://arxiv.org/abs/2609.04865) (2026-09) CoSkill: Joint Reinforcement Learning of Reasoning and Meta-Skill Agents for Hierarchical Skill Evolution
30. [2601.11658](https://arxiv.org/abs/2601.11658) (2026-01) Towards AGI A Pragmatic Approach Towards Self Evolving Agent
31. [2611.22299](https://arxiv.org/abs/2611.22299) (2026-11) Harnesses That Improve Themselves: A Unifying Framework for Self-Improving Agent Harnesses
32. [2611.27797](https://arxiv.org/abs/2611.27797) (2026-11) EvoTER: Evolving Embodied Agents via Tool-Use Experience and Reflection
33. [2611.05445](https://arxiv.org/abs/2611.05445) (2026-11) LIBRA: Programmatic Induction of Executable Tool Libraries
34. [2610.22511](https://arxiv.org/abs/2610.22511) (2026-10) AuditKIT: A Unified Evaluation Spine for Benchmarking, Judging, and Comparing Large Language Models and Agentic Systems
35. [2611.18504](https://arxiv.org/abs/2611.18504) (2026-11) Agentic AI for Discovering Fault-Tolerant Quantum Circuits
36. [2606.20683](https://arxiv.org/abs/2606.20683) (2026-06) From Question Answering to Task Completion: A Survey on Agent System and Harness Design
37. [2510.09721](https://arxiv.org/abs/2510.09721) (2025-10) A Comprehensive Survey on Benchmarks and Solutions in Software Engineering of LLM-Empowered Agentic System
38. [2611.23260](https://arxiv.org/abs/2611.23260) (2026-10) Software Engineering for LLM-Based Agents: A Lifecycle-Oriented Survey
39. [2308.00352](https://arxiv.org/abs/2308.00352) (2023-08) MetaGPT: Meta Programming for A Multi-Agent Collaborative Framework
40. [2311.04527](https://arxiv.org/abs/2311.04527) (2023-11) Extended Paper: API-driven Program Synthesis for Testing Static Typing Implementations
41. [2502.05664](https://arxiv.org/abs/2502.05664) (2025-02) CODESIM: Multi-Agent Code Generation and Problem Solving through Simulation-Driven Planning and Debugging
42. [2507.03616](https://arxiv.org/abs/2507.03616) (2025-07) EvoAgentX: An Automated Framework for Evolving Agentic Workflows
43. [2506.10055](https://arxiv.org/abs/2506.10055) (2025-06) TaskCraft: Automated Generation of Agentic Tasks
44. [2612.06334](https://arxiv.org/abs/2612.06334) (2026-11) SWO: Structured Workflow Optimization for Self-Improving AI Agents
45. [2510.05596](https://arxiv.org/abs/2510.05596) (2025-10) From Agentification to Self-Evolving Agentic AI for Wireless Networks: Concepts, Approaches, and Future Research Directions
46. [2608.18104](https://arxiv.org/abs/2608.18104) (2026-06) Self-Evolving Agents as Dynamic Graph Transformation: A Survey and New Perspective
47. [2604.18292](https://arxiv.org/abs/2604.18292) (2026-04) Agent-World: Scaling Real-World Environment Synthesis for Evolving General Agent Intelligence
48. [2605.22905](https://arxiv.org/abs/2605.22905) (2026-05) EVE-Agent: Evidence-Verifiable Self-Evolving Agents
49. [2608.03392](https://arxiv.org/abs/2608.03392) (2026-08) Self-Evolving Coding Agents
50. [2602.04837](https://arxiv.org/abs/2602.04837) (2026-02) Group-Evolving Agents: Open-Ended Self-Improvement via Experience Sharing
51. [2509.26354](https://arxiv.org/abs/2509.26354) (2025-09) Your Agent May Misevolve: Emergent Risks in Self-evolving LLM Agents
52. [2604.03964](https://arxiv.org/abs/2604.03964) (2026-04) SKILLFOUNDRY: Building Self-Evolving Agent Skill Libraries from Heterogeneous Scientific Resources
53. [2602.08234](https://arxiv.org/abs/2602.08234) (2026-02) SkillRL: Evolving Agents via Recursive Skill-Augmented Reinforcement Learning
54. [2605.06130](https://arxiv.org/abs/2605.06130) (2026-05) Skill1: Unified Evolution of Skill-Augmented Agents via Reinforcement Learning
55. [2610.25126](https://arxiv.org/abs/2610.25126) (2026-10) Trackable Skill Library Lifecycle Management for Agentic Reinforcement Learning
56. [2611.10840](https://arxiv.org/abs/2611.10840) (2026-11) Simple Test-Time Refinement for Plot-to-Code Generation via Visual-Code Diagnostics
57. [2602.17100](https://arxiv.org/abs/2602.17100) (2026-02) AgentConductor: Topology Evolution for Multi-Agent Competition-Level Code Generation
58. [2603.11515](https://arxiv.org/abs/2603.11515) (2026-03) Multi-Agent Collaboration for Automated Design Exploration on High Performance Computing Systems
59. [2610.27531](https://arxiv.org/abs/2610.27531) (2026-10) Automated Multi-Agent Organization Design: From Architecture Search to Organizational Learning
60. [2512.09443](https://arxiv.org/abs/2512.09443) (2025-12) A Human-AI Collaborative Workflow for Mathematical Discovery: A Case Study in Grover-Compatible Riemannian Optimization
61. [2607.25400](https://arxiv.org/abs/2607.25400) (2026-07) COVENANT: Natural-Language Workflow Compilation for Aligned Agent Execution
62. [2509.17325](https://arxiv.org/abs/2509.17325) (2025-09) Generalizable End-to-End Tool-Use RL with Synthetic CodeGym
63. [2606.06838](https://arxiv.org/abs/2606.06838) (2026-06) LLM Agent-Assisted Reverse Engineering with Quantitative Readability Metrics
64. [2608.30478](https://arxiv.org/abs/2608.30478) (2026-08) Agents in the Large: Perception-Centered Architecture for Persistent Agents
65. [2611.08318](https://arxiv.org/abs/2611.08318) (2026-11) Learning the Task or Learning the Verifier? Rethinking Criteria Exposure in Embodied Self-Improvement
66. [2607.19592](https://arxiv.org/abs/2607.19592) (2026-07) Knowledge-Centric Self-Improvement
67. [2608.24735](https://arxiv.org/abs/2608.24735) (2026-08) Meta$^n$: Recursive Self-Improvement through Emergent Depth
68. [2412.06176](https://arxiv.org/abs/2412.06176) (2024-12) AlphaVerus: Bootstrapping Formally Verified Code Generation through Self-Improving Translation and Treefinement
69. [2511.13646](https://arxiv.org/abs/2511.13646) (2025-11) Live-SWE-agent: Can Software Engineering Agents Self-Evolve on the Fly?
70. [2610.13335](https://arxiv.org/abs/2610.13335) (2026-10) AgentTune: A Unified Training Lifecycle for Tool-Using LLM Agents
71. [2610.19843](https://arxiv.org/abs/2610.19843) (2026-10) LAGO: Language Agents with Reusable Growing Options
72. [2606.07436](https://arxiv.org/abs/2606.07436) (2026-06) Skill-3D: Evolving Scene-Aware Skills for Agentic 3D Spatial Reasoning
73. [2406.12276](https://arxiv.org/abs/2406.12276) (2024-06) CodeNav: Beyond tool-use to using real-world codebases with LLM agents
74. [2610.17953](https://arxiv.org/abs/2610.17953) (2026-10) Agent-Reflex: Teaching Language Agents to Act Reflectively
75. [2603.00718](https://arxiv.org/abs/2603.00718) (2026-02) SkillCraft: Can LLM Agents Learn to Use Tools Skillfully?
76. [2609.07255](https://arxiv.org/abs/2609.07255) (2026-09) SkillAlign: Aligning Skill Interfaces for LLM-based Agents
77. [2511.20297](https://arxiv.org/abs/2511.20297) (2025-11) Improving Language Agents through BREW: Bootstrapping expeRientially-learned Environmental knoWledge
78. [2610.31326](https://arxiv.org/abs/2610.31326) (2026-10) AgenticEvolve: Evolutionary Program Search with Persistent Language Model Agents that Design and Run Experiments
79. [2512.00371](https://arxiv.org/abs/2512.00371) (2025-11) Evaluating LLMs in Open-Source Games
80. [2603.15707](https://arxiv.org/abs/2603.15707) (2026-03) SEMAG: Self-Evolutionary Multi-Agent Code Generation
81. [2609.37056](https://arxiv.org/abs/2609.37056) (2026-09) Evolving Towards Better Codes: LLM-Guided Search for High-Distance Binary Linear Codes
82. [2603.22386](https://arxiv.org/abs/2603.22386) (2026-03) From Static Templates to Dynamic Runtime Graphs: A Survey of Workflow Optimization for LLM Agents
83. [2508.01186](https://arxiv.org/abs/2508.01186) (2025-08) A Survey on Agent Workflow -- Status and Future
84. [2510.19747](https://arxiv.org/abs/2510.19747) (2025-10) Review of Tools for Zero-Code LLM Based Application Development
85. [2508.00083](https://arxiv.org/abs/2508.00083) (2025-07) A Survey on Code Generation with LLM-based Agents
86. [2504.09037](https://arxiv.org/abs/2504.09037) (2025-04) A Survey of Frontiers in LLM Reasoning: Inference Scaling, Learning to Reason, and Agentic Systems
87. [2405.20092](https://arxiv.org/abs/2405.20092) (2024-05) Divide-and-Conquer Meets Consensus: Unleashing the Power of Functions in Code Generation
88. [2308.08155](https://arxiv.org/abs/2308.08155) (2023-08) AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation
89. [2306.06371](https://arxiv.org/abs/2306.06371) (2023-06) A Comprehensive Review of State-of-The-Art Methods for Java Code Generation from Natural Language Text
90. [2409.11353](https://arxiv.org/abs/2409.11353) (2024-09) THaMES: An End-to-End Tool for Hallucination Mitigation and Evaluation in Large Language Models
91. [2511.12916](https://arxiv.org/abs/2511.12916) (2025-11) Fault2Flow: An AlphaEvolve-Optimized Human-in-the-Loop Multi-Agent System for Fault-to-Workflow Automation
92. [2602.01202](https://arxiv.org/abs/2602.01202) (2026-02) Workflow-R1: Group Sub-sequence Policy Optimization for Multi-turn Workflow Construction
93. [2505.04354](https://arxiv.org/abs/2505.04354) (2025-05) Optimization Problem Solving Can Transition to Evolutionary Agentic Workflows
94. [2606.00189](https://arxiv.org/abs/2606.00189) (2026-05) Learning to Construct Practical Agentic Systems
95. [2601.22037](https://arxiv.org/abs/2601.22037) (2026-01) Optimizing Agentic Workflows using Meta-tools
96. [2508.18298](https://arxiv.org/abs/2508.18298) (2025-08) Murakkab: Resource-Efficient Agentic Workflow Orchestration in Cloud Platforms
97. [2508.02959](https://arxiv.org/abs/2508.02959) (2025-08) Polymath: A Self-Optimizing Agent with Dynamic Hierarchical Workflow
98. [2509.02121](https://arxiv.org/abs/2509.02121) (2025-09) Batch Query Processing and Optimization for Agentic Workflows
99. [2611.13196](https://arxiv.org/abs/2611.13196) (2026-11) From Process Models to Composable Agentic Workflows: Combining BPMN, Agents and Enterprise Knowledge
100. [2601.00770](https://arxiv.org/abs/2601.00770) (2026-01) LLM Agents for Combinatorial Efficient Frontiers: Investment Portfolio Optimization
101. [2601.09635](https://arxiv.org/abs/2601.09635) (2026-01) Large-Scale Optimization Model Auto-Formulation: Harnessing LLM Flexibility via Structured Workflow
102. [2508.07407](https://arxiv.org/abs/2508.07407) (2025-08) A Comprehensive Survey of Self-Evolving AI Agents: A New Paradigm Bridging Foundation Models and Lifelong Agentic Systems
103. [2507.21046](https://arxiv.org/abs/2507.21046) (2025-07) A Survey of Self-Evolving Agents: What, When, How, and Where to Evolve on the Path to Artificial Super Intelligence
104. [2612.12551](https://arxiv.org/abs/2612.12551) (2026-12) SELAS: Self-Evolving Legal Agent System
105. [2512.18746](https://arxiv.org/abs/2512.18746) (2025-12) MemEvolve: Meta-Evolution of Agent Memory Systems
