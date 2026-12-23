*** Settings ***
Documentation       Obsidian's tablet layout on a Boox-sized screen (702 × 936 CSS px at 2×) with the e-ink look:
...                 the toolbar fits with tools, undo, page arrows and the text page; the pen card, the menu
...                 and the text page open; writing and flipping work as on the desktop.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open A Tablet With E-ink
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    tablet    eink


*** Test Cases ***
Obsidian Plays A Tablet With The E-ink Look
    ${info}=    Get Environment Info
    Should Be True    ${info}[mobile]    Obsidian's tablet layout
    Should Be Equal As Numbers    ${info}[dpr]    2
    JavaScript Should Be True    document.body.classList.contains('ink-eink')    the e-ink look is on

The Toolbar Fits With Tools, Undo, Page Arrows And The Text Page
    ${toolbar}=    Evaluate JavaScript    (() => { const t = document.querySelector('.workspace-leaf.mod-active .ink-toolbar'); const shown = (sel) => [...t.querySelectorAll(sel)].some((b) => b.offsetWidth > 0); return { fold: t.dataset.fold, overflow: t.scrollWidth > t.clientWidth + 1, arrows: shown("button[aria-label='Next page']"), undo: shown("button[aria-label='Undo']"), text: shown('.ink-tb-text'), pen: shown('.ink-tool-pen') }; })()
    Log    ${toolbar}
    Should Not Be True    ${toolbar}[overflow]    nothing sticks out of the toolbar
    Should Be True    ${toolbar}[pen] and ${toolbar}[undo] and ${toolbar}[arrows] and ${toolbar}[text]    ${toolbar}
    Take Screenshot    eink-ink-page

The Pen Card Opens
    Click Toolbar    .ink-tool-pen
    Wait For Element    .workspace-leaf.mod-active .ink-pop-pen
    Take Screenshot    eink-pen-options
    Press Keys    Escape

The Menu Opens
    Click Toolbar    .ink-tb-more
    Wait For Element    .workspace-leaf.mod-active .ink-pop-menu
    Take Screenshot    eink-menu
    Press Keys    Escape

Writing And Flipping To The Text Page Work On The Tablet
    Write Words    100    150    120    90
    Page Should Have    strokes=2
    ${responses}=    Evaluate    [["Written on a tablet"]]
    Configure Azure    responses=${responses}
    ${text}=    Flip To Text Page
    Vault File Should Contain    ${text}    Written on a tablet
    Sleep    1s    the e-ink look settles
    Take Screenshot    eink-text-page

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open A Tablet With E-ink
    Open Test Environment    tablet
    Set Plugin Settings    einkMode=on
    Open Ink Page
    Sleep    0.8s
