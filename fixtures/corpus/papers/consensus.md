# Agreement among unreliable machines

A replicated log lets a cluster survive crashes. One elected leader orders the entries, and an entry is
committed once a majority has stored it. When the leader disappears, followers time out and hold a new
election. We argue that this decomposition is easier to understand than earlier protocols.
