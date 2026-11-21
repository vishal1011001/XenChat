export function ForwardToList({conversations}) {
    const [convToDisplay, setConvToDisplay] = useState(conversations);
        
    return (
        <div className="">
            {convToDisplay.map(conversation => (
                <div className="flex flex-col">
                    <button type=""></button>
                    <p>Display Name</p>
                </div>
            ))}
        </div>
    )
}