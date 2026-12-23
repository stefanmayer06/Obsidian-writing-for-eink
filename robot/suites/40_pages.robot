*** Settings ***
Documentation       The pages of an ink page: the toolbar on a wide window, adding pages, their paper, the
...                 page overview, turning pages with the arrows and with a finger.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With A Wide Window
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    pages


*** Test Cases ***
On A Wide Window The Whole Toolbar Shows
    [Documentation]    1300 px: the whole bar, favourite pens included, needs about 1200.
    ${fold}=    Evaluate JavaScript    document.querySelector('.workspace-leaf.mod-active .ink-toolbar').dataset.fold
    Should Be Equal    ${fold}    0

Plus Adds A Page After This One And Goes There
    Click Toolbar    .ink-tb-addpage
    ${pages}=    Get Page Numbers
    Should Be Equal As Integers    ${pages}[count]    2
    Should Be Equal As Integers    ${pages}[index]    1
    Should Be Equal    ${pages}[label]    2 / 2

The Paper Of A Page Can Be Changed And The Writing Stays
    Write Word    100    150    200    40
    ${paper}=    Change Paper    grid    ivory
    Should Be Equal    ${paper}[style]    grid
    Should Be Equal    ${paper}[color]    ivory
    Should Be Equal As Integers    ${paper}[strokes]    1
    Take Screenshot    squared-page

The Page Overview Shows Every Page And Goes To The One Tapped
    Click Toolbar    .ink-tb-pagelabel
    Wait For Element    .modal.ink-pages-modal .ink-page-canvas
    Take Screenshot    pages
    ${tiles}=    Get Element Count    .modal.ink-pages-modal .ink-page-tile:not(.ink-page-add)
    Should Be Equal As Integers    ${tiles}    2
    Click    .modal.ink-pages-modal .ink-page-tile:first-child .ink-page-thumb
    Page Should Have    index=0

Swiping Left With A Finger Turns The Page
    ${index}=    Swipe Page    left
    Should Be Equal As Integers    ${index}    1

The Arrows Of The Toolbar Turn The Pages
    Click Toolbar    button[aria-label='Previous page']
    Page Should Have    index=0
    Click Toolbar    button[aria-label='Next page']
    Page Should Have    index=1

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment With A Wide Window
    Open Test Environment
    Open Ink Page
    Set Window Size    1300    1180
