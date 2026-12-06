METHOD Test_InRange
VAR_INPUT
END_VAR

CoUnit.TEST('Test_InRange');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// Arrange
sut.Cmd := 50;
sut.Enable := TRUE;
sut.Ramp := T#100MS;

// Act
sut();

// Assert
AssertEquals_INT(50, sut.Position, 'Test_InRange failed for Position');
AssertEquals_INT(0, sut.Clipped, 'Test_InRange failed for Clipped');
AssertEquals_BOOL(FALSE, sut.Alarm, 'Test_InRange failed for Alarm');
AssertEquals_BOOL(TRUE, sut.Settle = T#150MS, 'Test_InRange failed for Settle');
AssertEquals_BOOL(TRUE, sut.IsOpen, 'Test_InRange failed for IsOpen');

CoUnit.TEST_FINISHED();

END_METHOD
