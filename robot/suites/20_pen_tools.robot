*** Settings ***
Documentation       Writing with the pen: handwriting, a box snapped by holding the pen, the shape tool's arrow,
...                 a typed text box, saving; the side button's eraser, undo, the lasso and its action bar,
...                 the pen card.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With A Written Page
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    pen


*** Variables ***
${UNDO}         .ink-toolbar button[aria-label='Undo']


*** Test Cases ***
Every Stroke Lands On The Page
    [Documentation]    12 handwritten strokes, the box and the arrow; one text box.
    Page Should Have    strokes=14    texts=1

Holding The Pen Snaps A Box Into A Rectangle
    ${facts}=    Get Stroke Facts
    ${snapped}=    Evaluate    [p for p in $facts['poly'] if p['closed'] and p['n'] == 4]
    Should Not Be Empty    ${snapped}    ${facts}

The Shape Tool Draws An Arrow
    ${facts}=    Get Stroke Facts
    ${arrows}=    Evaluate    [p for p in $facts['poly'] if p['arrow']]
    Should Not Be Empty    ${arrows}    ${facts}

The Text Box Holds The Typed Text
    ${facts}=    Get Stroke Facts
    Should Be Equal    ${facts}[texts]    ${{ ["See [[Welcome]] for details"] }}

The Page Is Saved To Its File
    ${saved}=    Wait Until Ink File Has    ${INK}    strokes=14    texts=1
    Should Be True    ${saved}[data]    the ink data sits in a comment of the .ink.md file
    Take Screenshot    ink-page

The Side Button Of The Pen Erases And Undo Takes It Back
    ${before}=    Get Page Info
    Draw Line    155    146    155    178    side_button=${True}
    Page Should Have    strokes=${{ $before['strokes'] + 1 }}    texts=1
    Click Toolbar    ${UNDO}
    Page Should Have    strokes=${before}[strokes]

The Lasso Selects The List And The Action Bar Deletes It
    ${before}=    Get Page Info
    Click Toolbar    .ink-tool-lasso
    ${loop}=    Get Path Points    80,300    260,300    260,410    80,410    80,302    step=6
    Draw Stroke    ${loop}
    ${selected}=    Get Selection Size
    Should Be Equal As Integers    ${selected}    4    the two dashes and two words of the list
    Take Screenshot    lasso
    Click In Active Leaf    .ink-sel-delete
    Page Should Have    strokes=${{ $before['strokes'] - 4 }}
    Click Toolbar    ${UNDO}
    Page Should Have    strokes=${before}[strokes]
    [Teardown]    Select Tool And Finish    pen

The Pen Card Picks Pen And Colour And Remembers Them
    [Documentation]    The first tap on the pen picks it, a second tap on the picked pen opens its card.
    Click Toolbar    .ink-tool-lasso
    Click Toolbar    .ink-tool-pen
    Element Should Not Exist    .workspace-leaf.mod-active .ink-pop-pen
    Click Toolbar    .ink-tool-pen
    Wait For Element    .workspace-leaf.mod-active .ink-pop-pen
    Take Screenshot    pen-options
    Click In Active Leaf    .ink-pop-pen .ink-tile[aria-label='Brush']
    Click In Active Leaf    .ink-pop-pen .ink-swatch-btn[aria-label='Blue']
    ${tools}=    Get Tool State
    Should Be Equal    ${tools}[pen]    brush
    Should Be Equal    ${tools}[color]    \#1565c0
    ${saved}=    Get Plugin Setting    tools
    Should Be Equal    ${saved}[pen]    brush
    Press Keys    Escape
    [Teardown]    Select Tool And Finish    pen    pen=fountain    color=\#000000

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment With A Written Page
    Open Test Environment
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    Write Sample Page

Select Tool And Finish
    [Arguments]    ${tool}    &{options}
    Run Keyword And Ignore Error    Select Tool    ${tool}    &{options}
    Finish Test
