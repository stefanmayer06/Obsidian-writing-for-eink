*** Settings ***
Documentation       Fingers and erasers: two fingers undo, three redo, a palm next to the pen is ignored, two
...                 fingers zoom; the eraser end of the pen, the eraser's modes, scribbling out, the side
...                 button as Android reports it and set to the lasso, holding the pen to snap a shape.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With An Ink Page
Suite Teardown      Close Test Environment
Test Setup          Start With A Clean Page
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    gestures


*** Test Cases ***
Two Fingers Tap To Undo And Three To Redo
    Write Word    100    150
    Write Word    300    150
    Sleep    0.8s    the pen is away (fingers right after it are a palm)
    Two Fingers Tap
    Page Should Have    strokes=1
    Fingers Tap    3
    Page Should Have    strokes=2

Two Fingers Do Nothing When Their Undo Is Turned Off
    Set Plugin Settings    twoFingerUndo=${False}
    Write Word    100    150
    Sleep    0.8s
    Two Fingers Tap
    Page Should Have    strokes=1
    [Teardown]    Run Keywords    Set Plugin Settings    twoFingerUndo=${True}    AND    Finish Test

A Palm Landing While The Pen Writes Is Ignored
    Write Word    100    150
    Two Fingers Tap
    Page Should Have    strokes=1

Two Fingers Spread To Zoom In
    Sleep    0.8s    the pen is away (fingers right after it are a palm)
    ${before}=    Evaluate JavaScript    __t.surface().view.scale
    ${centre}=    Page To Window    500    600
    Touch Pinch    ${centre}[0]    ${centre}[1]    100    300
    Sleep    0.4s
    ${after}=    Evaluate JavaScript    __t.surface().view.scale
    Should Be True    ${after} > ${before} * 1.5    zoomed from ${before} to ${after}
    [Teardown]    Run Keywords    Reset Zoom    AND    Finish Test

The Eraser End Of The Pen Erases
    Write Word    100    150    200    30
    Draw With Eraser End    200,140    200,190
    Page Should Have    strokes=2

The Eraser Cuts Strokes In Two By Default
    Write Word    100    150    200    30
    Erase Across    200    140    200    190
    Page Should Have    strokes=2

The Stroke Eraser Takes Whole Strokes
    Write Word    100    150    200    30
    Write Word    100    250    200    30
    Select Tool    eraser    eraser=stroke
    Draw Line    200    140    200    190
    Page Should Have    strokes=1
    [Teardown]    Reset Eraser And Finish

The Lasso Eraser Takes What It Circles
    Write Word    100    150
    Write Word    100    250
    Write Word    500    150
    Select Tool    eraser    eraser=lasso
    ${loop}=    Get Path Points    80,120    260,120    260,300    80,300    80,122    step=6
    Draw Stroke    ${loop}
    Page Should Have    strokes=1
    [Teardown]    Reset Eraser And Finish

Scribbling Over A Word Erases It
    Write Word    100    150    200    30
    Write Word    100    300    200    30
    ${scribble}=    Get Path Points    100,160    300,163    100,166    300,169    100,172    300,175    100,178    300,181    step=4
    Draw Stroke    ${scribble}
    Page Should Have    strokes=1

The Side Button As Android Reports It Erases
    [Documentation]    Android reports the side button only while the pen hovers: a pen-down always says "left".
    Write Word    100    150    200    30
    ${line}=    Get Line Points    200    140    200    190
    Draw Stroke    ${line}    android_side_button=${True}
    Page Should Have    strokes=2

The Side Button Can Be The Lasso
    Set Plugin Settings    sideButton=lasso
    Write Word    100    150
    ${loop}=    Get Path Points    80,120    260,120    260,210    80,210    80,122    step=6
    Draw Stroke    ${loop}    side_button=${True}
    ${selected}=    Get Selection Size
    Should Be Equal As Integers    ${selected}    1
    Page Should Have    strokes=1
    [Teardown]    Run Keywords    Set Plugin Settings    sideButton=eraser    AND    Select Tool    pen    AND    Finish Test

Holding The Pen At The End Snaps A Circle
    Draw Circle    500    500    120    hold=900ms
    ${page}=    Get Page Objects
    Length Should Be    ${page}[strokes]    1
    Should Be True    ${page}[strokes][0][closed]    the stroke became a closed shape: ${page}[strokes][0]
    Page Should Have    shapes=1

Without Hold To Shape The Stroke Stays As Drawn
    Set Plugin Settings    holdToShape=${False}
    Draw Circle    500    500    120    hold=900ms
    ${info}=    Get Page Info
    Should Be Equal As Integers    ${info}[shapes]    0
    [Teardown]    Run Keywords    Set Plugin Settings    holdToShape=${True}    AND    Finish Test

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment With An Ink Page
    Open Test Environment
    Open Ink Page

Start With A Clean Page
    Add Page    end
    Select Tool    pen

Two Fingers Tap
    Fingers Tap    2

Fingers Tap
    [Arguments]    ${fingers}
    ${at}=    Page To Window    400    900
    Touch Tap    ${at}[0]    ${at}[1]    ${fingers}

Reset Eraser And Finish
    Run Keyword And Ignore Error    Select Tool    pen    eraser=partial
    Finish Test
