# Snakes and ladders

How a game starts:

```mermaid
flowchart TD
    subgraph Notes
        B["Board object<br/>2D array, n × n"]
        P["Player object<br/>Lives on board, owns a logger"]
    end

    subgraph SU["Start up"]
        M["main(): random(n)"] --> D
        T["Tests: fixed(6, 6)"] --> D
        D["Create dice shaker<br/>DiceRollerFactory"] --> CP(["Create player"])
        CP --> AB["Add to board<br/>Place on start square"]
        AB --> CL["Create logger<br/>One per player"]

        subgraph LCF["Logger creation flow"]
            LF(["Logger creation flow"]) --> PV["Pass player var<br/>Through an interface"]
            PV --> AC["Assign log colour<br/>Unique per player"]
            AC --> LR["Logger ready<br/>Prints player + dice roll"]
        end

        CL --> LF

        LR --> MP{"More players?"}
        MP -- yes --> CP
    end

    MP -- no --> SG["Start game<br/>Game(shaker, players)"]

    classDef dice fill:#E1F5EE,stroke:#0F6E56,color:#085041
    classDef logger fill:#EEEDFE,stroke:#534AB7,color:#3C3489
    class M,T,D dice
    class LF,PV,AC,LR logger
```

More notes.
