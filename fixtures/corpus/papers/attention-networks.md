# Sequence modelling with self-attention

We study an encoder-decoder architecture that dispenses with recurrence. Every token attends to every
other token through scaled dot-product attention, and several heads run in parallel so that each can
specialise. Position is injected with sinusoidal encodings. Training parallelises far better than with
recurrent networks, and translation quality improves.
