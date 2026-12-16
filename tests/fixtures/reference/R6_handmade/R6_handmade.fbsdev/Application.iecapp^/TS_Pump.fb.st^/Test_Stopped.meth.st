METHOD Test_Stopped
VAR_INPUT
END_VAR

CoUnit.TEST('Test_Stopped');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// Arrange
sut.Demand := 50;
sut.Run := FALSE;

// Act
sut();

// Assert
AssertEquals_INT(50, sut.Speed, 'Test_Stopped failed for Speed');
AssertEquals_BOOL(FALSE, sut.Flowing, 'Test_Stopped failed for Flowing');

CoUnit.TEST_FINISHED();

END_METHOD
