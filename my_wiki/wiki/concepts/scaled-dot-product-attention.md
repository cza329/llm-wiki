---
type: concept
title: Scaled Dot-Product Attention
created: 2026-07-22
updated: 2026-07-22
tags: [ai, math, attention-mechanism, deep-learning]
related: [multi-head-attention, transformer]
sources: ["Attention is all you need.md"]
---
# Scaled Dot-Product Attention

Το **Scaled Dot-Product Attention** είναι ο συγκεκριμένος τύπος υπολογισμού προσοχής που χρησιμοποιείται στην αρχιτεκτονική [Transformer](/wiki/entities/transformer.md). Λειτουργεί χαρτογραφώντας ένα ερώτημα (query) και ένα σύνολο ζευγών κλειδιού-τιμής (key-value pairs) σε μια έξοδο.

## Μαθηματικός Τύπος

Η έξοδος υπολογίζεται ως ένα σταθμισμένο άθροισμα των τιμών, όπου το βάρος κάθε τιμής προκύπτει από τη συνάφεια του ερωτήματος με το αντίστοιχο κλειδί. Ο τύπος είναι:

$$ \text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V $$

## Ο Ρόλος της Κλιμάκωσης ($\sqrt{d_k}$)

Ο παράγοντας κλιμάκωσης $\sqrt{d_k}$ είναι κρίσιμος για τη σταθερότητα της εκπαίδευσης. Για μεγάλες τιμές της διάστασης $d_k$, τα γινόμενα dot product τείνουν να μεγαλώνουν υπερβολικά, ωθώντας τη συνάρτηση softmax σε περιοχές με εξαιρετικά μικρές κλίσεις (vanishing gradients). Η διαίρεση με την τετραγωνική ρίζα της διάστασης counteracts αυτό το φαινόμενο, διατηρώντας τις κλίσεις σε χρήσιμα επίπεδα.

Αυτός ο μηχανισμός είναι ταχύτερος και πιο αποδοτικός σε χώρο από την additive attention, καθώς μπορεί να υλοποιηθεί χρησιμοποιώντας highly optimized κώδικα πολλαπλασιασμού πινάκων.