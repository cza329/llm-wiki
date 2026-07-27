---
type: source
title: "Attention Is All You Need"
created: 2026-07-22
updated: 2026-07-22
tags: [ai, deep-learning, nlp, transformer, research-paper]
related: [transformer, multi-head-attention, positional-encoding, scaled-dot-product-attention, encoder-decoder-architecture]
sources: ["Attention is all you need.md"]
---
# Attention Is All You Need

Αυτή η πηγή αποτελεί το θεμελιώδες ερευνητικό έγγραφο (NIPS 2017) που εισήγαγε την αρχιτεκτονική **Transformer**. Το έγγραφο προτείνει ένα νέο μοντέλο ακολουθιακής μεταγωγής (sequence transduction) που βασίζεται αποκλειστικά σε μηχανισμούς προσοχής (attention mechanisms), εξαλείφοντας πλήρως την ανάγκη για επαναληπτικά (RNN) ή συνελιξιακά (CNN) δίκτυα.

## Βασικά Ευρήματα

*   **Υπεροχή Απόδοσης**: Το μοντέλο πέτυχε νέο state-of-the-art σκορ BLEU 28.4 στη μετάφραση Αγγλικών-Γερμανικών (WMT 2014) και 41.8 στα Αγγλικά-Γαλλικά, ξεπερνώντας όλα τα προηγούμενα μοντέλα (συμπεριλαμβανομένων των ensemble).
*   **Αποδοτικότητα Εκπαίδευσης**: Η εκπαίδευση του μεγάλου μοντέλου ολοκληρώθηκε σε 3.5 ημέρες χρησιμοποιώντας 8 GPUs NVIDIA P100, αντιπροσωπεύοντας ένα κλάσμα του υπολογιστικού κόστους των ανταγωνιστικών μοντέλων της εποχής.
*   **Παραλληλισμός**: Σε αντίθεση με τα RNN που απαιτούν σειριακή επεξεργασία ($O(n)$), το Transformer επιτρέπει πλήρη παραλληλισμό των υπολογισμών εντός μιας ακολουθίας, μειώνοντας τον αριθμό των σειριακών λειτουργιών σε $O(1)$.

## Αρχιτεκτονικές Καινοτομίες

Το έγγραφο περιγράφει λεπτομερώς τη δομή **Encoder-Decoder** αποτελούμενη από στρώματα αυτο-προσοχής (self-attention) και fully connected δίκτυα θέσης προς θέση (position-wise feed-forward networks). Κρίσιμα συστατικά που αναλύονται περιλαμβάνουν τον μηχανισμό **Scaled Dot-Product Attention** για σταθεροποίηση των κλίσεων και το **Multi-Head Attention** για την παράλληλη μάθηση διαφορετικών αναπαραστασιακών υπόχωρων.

Για περισσότερες λεπτομέρειες σχετικά με την αρχιτεκτονική, δείτε τις σελίδες [Transformer](/wiki/entities/transformer.md) και [Multi-Head Attention](/wiki/concepts/multi-head-attention.md).