METHOD Test_OverRange
VAR_INPUT
END_VAR

CoUnit.TEST('Test_OverRange');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// Arrange
sut.Cmd := 150;
sut.Enable := TRUE;
sut.Ramp := T#0MS;

// Act
sut();

// Assert
AssertEquals_INT(100, sut.Position, 'Test_OverRange failed for Position');
AssertEquals_INT(50, sut.Clipped, 'Test_OverRange failed for Clipped');
AssertEquals_BOOL(TRUE, sut.Alarm, 'Test_OverRange failed for Alarm');
AssertEquals_BOOL(TRUE, sut.IsOpen, 'Test_OverRange failed for IsOpen');

CoUnit.TEST_FINISHED();

END_METHOD
