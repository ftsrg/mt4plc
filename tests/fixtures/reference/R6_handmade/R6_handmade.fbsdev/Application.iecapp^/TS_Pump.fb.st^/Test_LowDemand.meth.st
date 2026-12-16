METHOD Test_LowDemand
VAR_INPUT
END_VAR

CoUnit.TEST('Test_LowDemand');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// Arrange: a demand below the minimum speed of 10
sut.Demand := 5;
sut.Run := TRUE;

// Act
sut();

// Assert
AssertEquals_INT(10, sut.Speed, 'Test_LowDemand failed for Speed');
AssertEquals_BOOL(FALSE, sut.Flowing, 'Test_LowDemand failed for Flowing');

CoUnit.TEST_FINISHED();

END_METHOD
