METHOD Test_Disabled
VAR_INPUT
END_VAR

CoUnit.TEST('Test_Disabled');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// Arrange
sut.Cmd := 30;
sut.Enable := FALSE;
sut.Ramp := T#0MS;

// Act
sut();

// Assert
AssertEquals_INT(0, sut.Position, 'Test_Disabled failed for Position');
AssertEquals_INT(30, sut.Clipped, 'Test_Disabled failed for Clipped');
AssertEquals_BOOL(FALSE, sut.Alarm, 'Test_Disabled failed for Alarm');
AssertEquals_BOOL(FALSE, sut.IsOpen, 'Test_Disabled failed for IsOpen');

CoUnit.TEST_FINISHED();

END_METHOD
