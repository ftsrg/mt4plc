METHOD Test3
VAR_INPUT
END_VAR

CoUnit.TEST('Test3');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.x0 := TRUE;
sut.x1 := FALSE;
sut.x2 := FALSE;
sut.x3 := TRUE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.y0, 'Test3 failed for y0');
AssertEquals_BOOL(FALSE, sut.y1, 'Test3 failed for y1');

CoUnit.TEST_FINISHED();

END_METHOD
