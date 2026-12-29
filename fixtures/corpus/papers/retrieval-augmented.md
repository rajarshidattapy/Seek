# Grounding language models in retrieved documents

A generator that relies only on its weights invents facts. We pair it with a dense passage index: the
question is embedded, the nearest passages are fetched, and the model answers conditioned on them.
Answers become more factual, and knowledge can be updated without retraining.
