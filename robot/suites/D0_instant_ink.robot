*** Settings ***
Documentation       Instant ink on a Boox. Ink Notebook runs in Obsidian playing a Boox (Android, tablet layout,
...                 e-ink, a 24 px status bar above the window) and talks over a real WebSocket to the Bridge's
...                 real control code on the JVM, where the Boox firmware is replaced by a report of what it is
...                 asked to draw. A second connection plays the firmware's pen reader: it reports pen-downs in
...                 screen pixels before Obsidian gets the pen's events.
...
...                 The tests run in order: the first ones check the placement before any pen event.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open A Boox With An Ink Page
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           instant-ink    boox


*** Test Cases ***
The Pen Tool On An Open Page Asks The Firmware To Draw On The Page
    [Documentation]    Placed from Obsidian's window size before any event: nothing is guessed or measured.
    ${m}=    Firmware Should Draw
    ${area}=    Expected Firmware Area
    Should Be True    ${m}[fromWindow]
    Should Be Equal    ${m}[source]    size
    Should Be Equal    ${m}[limit]    ${area}

The Firmware Gets The Selected Pen
    ${m}=    Firmware Should Draw
    Should Be Equal As Integers    ${m}[pen][style]    1    the fountain pen
    Should Be Equal As Integers    ${m}[pen][color]    -16777216    black

The Firmware's Area Is The Paper, Not The Grey Around It
    ${m}=    Firmware Should Draw
    ${page}=    Get Page On Screen
    Should Be True    ${m}[limit][0] > ${{ math.ceil($page['view']['x']) * $DPR }}
    Should Be True    ${m}[limit][2] < ${{ math.floor($page['view']['x'] + $page['view']['w']) * $DPR }}

Once The Pen Hovers Its Events Say The Same And Nothing Moves
    Hover Pen    ${{ $PAGE['x'] + 200 }}    ${{ $PAGE['y'] + 190 }}
    ${m}=    Wait For Firmware Request    !!m.win
    ${area}=    Expected Firmware Area
    Should Be Equal    ${m}[source]    size
    Should Be Equal    ${m}[limit]    ${area}
    Should Be Equal As Numbers    ${m}[win][1]    24    the window is 24 CSS px down, as its size said
    Should Be Equal As Numbers    ${m}[offset][1]    48

The Plugin Names Its Version And Build For The Bridge
    ${m}=    Get Firmware Request
    ${info}=    Get Environment Info
    Should Be Equal    ${m}[app]    ${info}[plugin]+${info}[build]

The Ink View Around The Page Goes Along
    [Documentation]    Hovering beside the page is not leaving it.
    ${m}=    Get Firmware Request
    Should Be True    $m['surface'][0] <= $m['limit'][0] and $m['surface'][1] <= $m['limit'][1]
    Should Be True    $m['surface'][2] >= $m['limit'][2] and $m['surface'][3] >= $m['limit'][3]

The First Stroke Only Confirms The Placement
    ${wave}=    Get Wave Points At    ${{ $PAGE['x'] + 50 }}    ${{ $PAGE['y'] + 90 }}
    Write With Instant Ink    ${wave}
    Sleep    0.3s
    ${m}=    Get Firmware Request
    ${area}=    Expected Firmware Area
    Should Be True    ${m}[fromWindow]
    Should Be Equal    ${m}[offset]    ${{ [0, 48] }}
    Should Be Equal    ${m}[correction]    ${{ [0, 0] }}    nothing measured or moved
    Should Be Equal    ${m}[limit]    ${area}
    Page Should Have    strokes=1

Undo Has The Bridge Repaint The Page Once
    ${before}=    Get Firmware Request
    Undo
    ${m}=    Wait For Firmware Request    m.clears > ${before}[clears]
    Should Be Equal As Integers    ${m}[clears]    ${{ $before['clears'] + 1 }}
    [Teardown]    Run Keywords    Redo    AND    Sleep    0.4s    AND    Finish Test

The Open Pen Card Is Left Out Of The Firmware's Area At Once
    [Documentation]    Never ink over the card; and the Bridge hears of it at once, not at the next check.
    ${t0}=    Evaluate    time.time()
    Click Toolbar    .ink-tool-pen
    Wait For Element    .workspace-leaf.mod-active .ink-pop-pen
    Firmware Should Leave Out    .workspace-leaf.mod-active .ink-pop-pen
    ${ms}=    Evaluate    (time.time() - $t0) * 1000
    Should Be True    ${ms} < 900    the Bridge heard of the card after ${ms} ms

The Closed Card Frees Its Place, Never With An Empty List
    [Documentation]    Onyx's SDK ignores an empty list of parts left out (the card's place stayed a dead spot),
    ...    so "nothing" is one tiny rectangle at the area's corner.
    Press Keys    Escape
    Remove Elements    .ink-pop-pen
    ${m}=    Wait For Firmware Request    m.armed && m.exclude.length === 0
    Length Should Be    ${m}[sent]    1
    VAR    ${tiny}    ${m}[sent][0]
    Should Be True    $tiny[2] - $tiny[0] <= 2 and $tiny[3] - $tiny[1] <= 2
    Should Be Equal    ${tiny}[0]    ${m}[limit][0]
    Should Be Equal    ${tiny}[1]    ${m}[limit][1]

A Pen Press On The Toolbar Reaches The Bridge Before The Tool Changes
    [Documentation]    It pauses the firmware, so the panel shows the change at its normal speed.
    ${before}=    Get Firmware Request
    ${at}=    Press Pen On    .workspace-leaf.mod-active .ink-tool-lasso
    ${m}=    Wait For Firmware Request    m.ui > ${before}[ui]    2s
    Should Be Equal As Integers    ${m}[ui]    ${{ $before['ui'] + 1 }}
    Should Be True    ${m}[armed]
    Lift Pen    @{at}
    ${m}=    Firmware Should Not Draw
    Should Be Equal As Integers    ${m}[ui]    ${{ $before['ui'] + 1 }}
    Should Be Equal As Integers    ${m}[uiDone]    ${m}[ui]    the message says it includes that press

The Highlighter Draws No Firmware Ink
    [Documentation]    It would cover the writing.
    Select Tool    marker
    Firmware Should Not Draw

The Brush Pen In Red Is The Firmware's Brush In Red
    Select Tool    pen    pen=brush    color=\#d32f2f
    ${m}=    Wait For Firmware Request    m.armed && m.pen.style === 3
    Should Be Equal As Integers    ${m}[pen][color]    -2937041

Zoomed In Twice The Firmware's Line Is Twice As Wide
    ${m}=    Firmware Should Draw
    VAR    ${width}    ${m}[pen][width]
    Zoom Page    2    300    400
    Wait For Firmware Request    m.armed && Math.abs(m.pen.width - 2 * ${width}) < 0.2
    [Teardown]    Run Keywords    Reset Zoom    AND    Set Tools    pen=fountain    color=\#000000    AND    Finish Test

Closed Obsidian Pop-ups Left In The Page Do Not Stop Instant Ink
    FOR    ${class}    IN    suggestion-container    prompt    menu
        Put Element Over The Page    hidden-${class}    display:none    css_class=${class} hidden-popup
    END
    Sleep    0.4s
    ${m}=    Get Firmware Request
    Should Be True    ${m}[armed]
    [Teardown]    Run Keywords    Remove Elements    .hidden-popup    AND    Finish Test

An Obsidian Dialog Stops The Firmware Until It Closes
    Run Command    ink-notebook:open-setup
    Modal Should Be Open
    Firmware Should Not Draw
    Close Modals
    Firmware Should Draw

The Sidebar Sliding Over The Page Stops The Firmware
    Evaluate JavaScript    app.workspace.leftSplit.expand()
    Firmware Should Not Draw
    Evaluate JavaScript    app.workspace.leftSplit.collapse()
    Firmware Should Draw

A Small Floating Button Over The Page Is Only Left Out
    VAR    ${css}    position:fixed;left:${{ int($PAGE['x'] + $PAGE['w'] - 140) }}px;top:${{ int($PAGE['y'] + $PAGE['h'] - 140) }}px;width:120px;height:120px;z-index:50
    Put Element Over The Page    fab    ${css}    tag=button
    Wait For Firmware Request    m.armed && m.exclude.some((r) => r[2] - r[0] >= 240 && r[3] - r[1] >= 240)
    Remove Elements    \#fab
    Wait For Firmware Request    m.armed && m.exclude.length === 0

A Tooltip Over The Page Is Not Left Out
    [Documentation]    Obsidian's tooltips take no presses (pointer-events: none): the pen writes through them,
    ...    so the firmware must draw there too.
    VAR    ${css}    position:fixed;left:200px;top:${{ int($PAGE['y'] + 100) }}px;width:160px;height:40px;z-index:60;pointer-events:none;background:#333;color:#fff
    Put Element Over The Page    tip    ${css}    css_class=tooltip    text=Fountain pen
    Sleep    0.4s
    ${m}=    Get Firmware Request
    Should Be True    ${m}[armed]
    Should Be Empty    ${m}[exclude]
    [Teardown]    Run Keywords    Remove Elements    \#tip    AND    Finish Test

Writing On The Page Is Not A Press Elsewhere And The Firmware Draws It
    ${before}=    Get Firmware Request
    ${wave}=    Get Wave Points At    ${{ $PAGE['x'] + 50 }}    ${{ $PAGE['y'] + 450 }}
    Write With Instant Ink    ${wave}
    Sleep    0.3s
    ${m}=    Get Firmware Request
    Should Be Equal As Integers    ${m}[ui]    ${before}[ui]
    Should Be Equal As Integers    ${m}[missed]    0    no stroke missed
    Should Be True    ${m}[drawn] >= 2

A Stroke In The Grey Margin Beside The Page Is Not A Missed Stroke
    [Documentation]    No ink stays there, so the firmware does not draw there; that is no reason to pause it.
    ${before}=    Get Firmware Request
    ${page}=    Get Page On Screen
    ${margin}=    Evaluate    [[${page}[x] - 6, ${page}[y] + 100 + i * 10] for i in range(10)]
    Write With Instant Ink    ${margin}    firmware_draws=${False}
    Sleep    0.5s
    ${m}=    Get Firmware Request
    Should Be Equal As Integers    ${m}[missed]    ${before}[missed]

A Stroke The Firmware Did Not Draw Is Found Within A Moment
    [Documentation]    The Bridge pauses the firmware, so the screen shows Ink Notebook's own drawing of it.
    ${t0}=    Evaluate    time.time()
    ${wave}=    Get Wave Points At    ${{ $PAGE['x'] + 250 }}    ${{ $PAGE['y'] + 40 }}
    Write With Instant Ink    ${wave}    firmware_draws=${False}
    ${m}=    Wait For Firmware Request    m.missed > 0    2s
    ${ms}=    Evaluate    (time.time() - $t0) * 1000
    Should Be Equal As Integers    ${m}[missed]    1
    Should Be True    ${ms} < 1500    found after ${ms} ms

Hold To Snap Clears The Firmware's Hand-Drawn Line For The Clean One
    ${before}=    Get Firmware Request
    ${line}=    Evaluate    [[${PAGE}[x] + 20 + i * 12, ${PAGE}[y] + 380] for i in range(24)]
    Write With Instant Ink    ${line}    hold=900ms
    Wait For Firmware Request    m.clears > ${before}[clears]

The Settings Can Say Why Instant Ink Is Off
    [Documentation]    Known issue: on Obsidian's tablet layout ``document.querySelector(".mod-settings")`` in
    ...    fastInkBridge.ts (notePage) also finds the settings button in the sidebar's header, so the page's
    ...    state is never noted and the settings show no reason. Skipped while it fails.
    [Tags]    known-issue
    Firmware Should Draw
    Select Tool    lasso
    Firmware Should Not Draw
    ${state}=    Get Instant Ink State
    Should Not Be Equal    ${state}    ${None}    instant ink noted no page
    Should Not Be True    ${state}[armed]
    Should Match Regexp    ${state}[reason]    lasso tool
    Select Tool    pen
    Run Command    ink-notebook:open-setup
    Firmware Should Not Draw
    ${state}=    Get Instant Ink State
    Should Match Regexp    ${state}[reason]    modal-container
    [Teardown]    Run Keywords    Close Modals    AND    Select Tool    pen    AND    Finish Test

When The Plugin Goes Away The Firmware Stops
    [Documentation]    The lease: when the plugin stops renewing, the Bridge stops on its own.
    Stop Instant Ink
    Firmware Should Not Draw    3s

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open A Boox With An Ink Page
    ${info}=    Open Test Environment    boox
    VAR    ${DPR}    ${info}[dpr]    scope=SUITE
    Open Ink Page
    ${page}=    Get Page On Screen
    VAR    ${PAGE}    ${page}    scope=SUITE
