*** Settings ***
Documentation       Diagrams: flowchart shapes from the object library, arrows that attach (straight and elbow),
...                 the fill tool, labels typed into shapes, keeping a selection in My library, items of an
...                 Excalidraw library in the vault; Mermaid diagrams from notes and pasted, placed as ink.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment For Diagrams
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    diagrams


*** Variables ***
${PANEL}        .workspace-leaf.mod-active .ink-library-panel
${FLOW}         Flow/Attachments/Flow.ink.md
${DIAGRAMS}     Diagrams/Attachments/Diagrams.ink.md
${NOTE}         Games/Snakes and ladders.md


*** Test Cases ***
The Object Library Lists Flowchart Shapes, My Library And The Libraries In The Vault
    Open File    ${FLOW}
    Run Command    ink-notebook:object-library
    Wait For Element    ${PANEL} .ink-library-tile[aria-label='Process']
    ${sources}=    Get Library Sources
    List Should Contain Value    ${sources}    Flowchart
    List Should Contain Value    ${sources}    My library
    List Should Contain Value    ${sources}    Servers

Shapes Are Placed With A Tap And An Arrow Drawn Between Them Attaches To Both
    Place From Library    Process    200    200
    Place From Library    Decision    200    480
    Select Tool    shape    shape=arrow
    Draw Line    200    200    200    480
    ${page}=    Get Page Objects
    VAR    ${process}    ${page}[strokes][0]
    VAR    ${decision}    ${page}[strokes][1]
    VAR    ${arrow}    ${page}[strokes][2]
    Should Be True    ${process}[closed] and ${decision}[closed]
    Should Be Equal    ${arrow}[from]    ${process}[id]
    Should Be Equal    ${arrow}[to]    ${decision}[id]

The Fill Tool Fills A Shape
    Select Tool    fill    fillColor=\#fff3bf    fillStyle=solid
    Pen Tap    200    480
    ${page}=    Get Page Objects
    Should Be Equal    ${page}[strokes][1][fill]    \#fff3bf

The Text Tool Labels The Shape It Is Tapped Into
    Type Into Shape    200    200    Start
    ${page}=    Get Page Objects
    Should Be Equal    ${page}[texts][0][text]    Start
    Should Be Equal    ${page}[texts][0][container]    ${page}[strokes][0][id]
    Should Be Equal    ${page}[texts][0][align]    center

An Elbow Arrow Attaches Too And Keeps Right Angles
    Place From Library    Start / end    480    700
    Select Tool    shape    shape=elbow
    Draw Line    200    480    480    700
    ${page}=    Get Page Objects
    VAR    ${elbow}    ${page}[strokes][-1]
    Should Be Equal    ${elbow}[from]    ${page}[strokes][1][id]
    Should Be Equal    ${elbow}[to]    ${page}[strokes][-2][id]
    Should Be True    ${elbow}[square]    every segment is horizontal or vertical
    Should Be True    ${elbow}[n] >= 3
    Type Into Shape    480    700    Done

To Library Keeps The Selection In My Library As An Excalidraw Library
    Select Tool    lasso
    Pen Tap    110    480
    Click In Active Leaf    .ink-sel-library
    Wait Until JavaScript Is True    document.activeElement?.matches('.modal input')    3s
    ...    message=the name prompt has its field focused (with the suggested name selected)
    Type Text    Yellow decision
    Press Keys    Enter
    ${items}=    Get My Library
    Should Be Equal    ${items}[0][name]    Yellow decision
    Should Be Equal    ${items}[0][types][0]    diamond
    Should Be Equal    ${items}[0][fill]    \#fff3bf
    Click    ${PANEL} .ink-library-source[aria-label='My library']
    Wait For Element    ${PANEL} .ink-library-tile[aria-label='Yellow decision']

An Item Of An Excalidraw Library In The Vault Is Placed With Its Hatching And Label
    Click    ${PANEL} .ink-library-source[aria-label='Servers']
    Place From Library    Labelled box    200    900
    ${page}=    Get Page Objects
    VAR    ${box}    ${page}[strokes][-1]
    Should Be Equal    ${box}[fill]    \#a5d8ff
    Should Be Equal    ${box}[fillStyle]    hatch
    Should Be Equal    ${page}[texts][-1][text]    Server
    Should Be Equal    ${page}[texts][-1][container]    ${box}[id]
    Remove Notices
    Take Screenshot    flowchart

Fills, Attached Arrows And Labels Are Saved
    Select Tool    pen
    Vault File Should Match    ${FLOW}    \ f:a5d8ff s:h    timeout=8s
    Vault File Should Contain    ${FLOW}    \ f:fff3bf
    ${arrows}=    Count Matches In Vault File    ${FLOW}    \ a:\\S+ b:\\S+
    Should Be Equal As Integers    ${arrows}    2
    ${labels}=    Count Matches In Vault File    ${FLOW}    "container":
    Should Be Equal As Integers    ${labels}    3
    [Teardown]    Run Keywords    Run Keyword And Ignore Error    Click    ${PANEL} .ink-library-close    AND    Finish Test

The Mermaid Block Under The Cursor Of A Note Fills The Dialog
    Open File    ${NOTE}    view_type=markdown
    Put Cursor Before    subgraph LCF
    Run Command    ink-notebook:add-mermaid
    ${dialog}=    Get Mermaid Dialog
    Should Start With    ${dialog}[code]    flowchart TD
    Should Contain    ${dialog}[code]    class LF,PV,AC,LR logger
    Should Be Equal    ${dialog}[name]    Snakes and ladders    named after the note
    Should Be Equal    ${dialog}[status]    14 shapes, 12 arrows.
    Should Be True    ${dialog}[preview] > 100    it shows the diagram as ink
    Take Screenshot    mermaid-dialog
    Click    .ink-mermaid-modal button.mod-cta
    ${kept}=    Vault File Should Contain    Ink libraries/Mermaid/Snakes and ladders.md    flowchart TD
    Should Match Regexp    ${kept}    ^```mermaid\\nflowchart TD\\n[\\s\\S]*class LF,PV,AC,LR logger\\n```\\n$

A Diagram Added On An Ink Page Is Ready To Be Placed And A Tap Puts It On The Page
    Open File    ${DIAGRAMS}
    Run Command    ink-notebook:object-library
    Click    ${PANEL} .ink-library-source[aria-label='Mermaid']
    Wait For Element    ${PANEL} .ink-library-tile[aria-label='Snakes and ladders']
    Click    ${PANEL} button[aria-label='Add a Mermaid diagram…']
    Wait For Element    .ink-mermaid-modal .ink-mermaid-code
    Set Mermaid Code    graph LR\n A([Draft]) --> B{Review}\n B -->|ok| C[(Publish)]\n B -. changes .-> A
    Get Mermaid Dialog
    Fill Input    .ink-mermaid-name input    Review loop
    Click    .ink-mermaid-modal button.mod-cta
    Wait For Element    ${PANEL} .ink-library-tile.is-active[aria-label='Review loop']    state=attached
    ${tools}=    Get Tool State
    Should Be Equal    ${tools}[tool]    stamp
    ${stamp}=    Evaluate JavaScript    __t.surface().stamp?.name
    Should Be Equal    ${stamp}    Review loop
    Pen Tap    500    160
    ${page}=    Get Page Objects
    ${arrows}=    Evaluate    [s for s in $page['strokes'] if s['from'] and s['to']]
    Length Should Be    ${arrows}    3
    ${labels}=    Evaluate    [t['text'] for t in $page['texts'] if t['container']]
    FOR    ${label}    IN    Draft    Review    Publish
        List Should Contain Value    ${labels}    ${label}
    END

A Big Diagram Is Placed Whole On A Page Of Its Own
    [Documentation]    Subgraphs, 14 shapes with labels, 12 attached arrows, its colours; it fills most of the page.
    Add Page    end
    Sleep    0.3s
    Unfold Library Panel
    Place From Library    Snakes and ladders    500    707
    ${page}=    Get Page Objects
    Length Should Be    ${page}[strokes]    29
    ${arrows}=    Evaluate    [s for s in $page['strokes'] if s['from'] and s['to']]
    Length Should Be    ${arrows}    12
    ${labels}=    Evaluate    [t for t in $page['texts'] if t['container']]
    Length Should Be    ${labels}    14
    ${fills}=    Evaluate    {s['fill'] for s in $page['strokes'] if s['fill']}
    Should Contain    ${fills}    \#e1f5ee
    Should Contain    ${fills}    \#eeedfe
    ${texts}=    Evaluate    [t['text'] for t in $page['texts']]
    List Should Contain Value    ${texts}    yes
    ${height}=    Evaluate    max(s['maxY'] for s in $page['strokes']) - min(s['minY'] for s in $page['strokes'])
    Should Be True    ${page}[h] * 0.7 < ${height} < ${page}[h]    height ${height} of a ${page}[h] page
    Select Tool    pen
    Unfold Library Panel
    Remove Notices
    Take Screenshot    mermaid

The Placed Diagrams Are Saved With Their Arrows And Labels
    Vault File Should Contain    ${DIAGRAMS}    \ f:e1f5ee    timeout=8s
    ${arrows}=    Count Matches In Vault File    ${DIAGRAMS}    \ a:\\S+ b:\\S+
    Should Be Equal As Integers    ${arrows}    15
    ${labels}=    Count Matches In Vault File    ${DIAGRAMS}    "container":
    Should Be Equal As Integers    ${labels}    17

A Diagram Can Be Removed From The Library
    Click    ${PANEL} .ink-library-tile[aria-label='Review loop'] .ink-library-remove
    Wait Until JavaScript Is True
    ...    !app.vault.getAbstractFileByPath('Ink libraries/Mermaid/Review loop.md') && !document.querySelector(".ink-library-tile[aria-label='Review loop']")
    ...    5s    message=its note goes to the trash and its tile away
    [Teardown]    Run Keywords    Run Keyword And Ignore Error    Click    ${PANEL} .ink-library-close    AND    Finish Test

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment For Diagrams
    Open Test Environment
    Set Window Size    1100    1180
    Copy Fixture To Vault    diagrams/Servers.excalidrawlib    Libraries/Servers.excalidrawlib
    Copy Fixture To Vault    diagrams/snakes-and-ladders.md    ${NOTE}
    Create Vault File    ${FLOW}    ---\nink-notebook: 1\n---\n
    Create Vault File    ${DIAGRAMS}    ---\nink-notebook: 1\n---\n
    Sleep    1s    Obsidian indexes them

Place From Library
    [Documentation]    Pick an item of the object library and tap where it goes.
    [Arguments]    ${item}    ${x}    ${y}
    Click    ${PANEL} .ink-library-tile[aria-label='${item}']
    Pen Tap    ${x}    ${y}

Type Into Shape
    [Documentation]    The text tool: tap into a shape and type its label.
    [Arguments]    ${x}    ${y}    ${text}
    Select Tool    text
    Pen Tap    ${x}    ${y}
    Sleep    0.2s
    Type Text    ${text}
    Press Keys    Escape
